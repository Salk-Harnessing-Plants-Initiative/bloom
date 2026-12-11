"""Bloom's genome tables and variant-set functions, kept in memory for `genome variants` tests.

Each function makes the checks the variant-set migrations make, with the same messages and error
codes, so a request real Bloom would refuse is refused here too. The version has a ready browser
build whose bgzip FASTA and indexes are in storage, as `genome index` leaves them.
"""

import gzip
import hashlib
import re

import httpx
from click.testing import CliRunner
from genome_browser_fake import _Call, refusal
from scrna_fake_db import FakeClient

from bloomctl.cli import cli

GENOME = "sbicolor.btx623"
CHR1 = "ACGTACGTAC" * 10
CHR2 = "TTTTAAAAGG" * 3
ME = "writer-uid"
BUILD_FOLDER = f"{GENOME}/v1/browser/b1"
_SHA256 = re.compile(r"[0-9a-f]{64}")
_PIECE = re.compile(r"variants\.[0-9]{4}\.vcf\.gz(\.csi)?")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def browser_files(tmp_path) -> dict[str, bytes]:
    """The browser build's bgzip FASTA and its two indexes, made with htslib."""
    import pysam
    from pysam.libcbgzf import BGZFile

    fasta = tmp_path / "genome.fa.gz"
    with BGZFile(str(fasta), "wb") as fh:
        fh.write(f">Chr1\n{CHR1}\n>Chr2\n{CHR2}\n".encode())
    pysam.faidx(str(fasta))
    return {name: (tmp_path / name).read_bytes()
            for name in ("genome.fa.gz", "genome.fa.gz.fai", "genome.fa.gz.gzi")}


def files_ok(files) -> bool:
    """genome_variant_files_ok: pieces 0001..N, each .vcf.gz (with its contigs) and .csi."""
    if not isinstance(files, dict) or not files or len(files) % 2:
        return False
    wanted = {f"variants.{n:04d}.vcf.gz{end}" for n in range(1, len(files) // 2 + 1)
              for end in ("", ".csi")}
    return set(files) == wanted and all(
        isinstance(f, dict)
        and set(f) == ({"sha256", "bytes"} if name.endswith(".csi")
                       else {"sha256", "bytes", "contigs"})
        and isinstance(f["sha256"], str) and _SHA256.fullmatch(f["sha256"]) is not None
        and type(f["bytes"]) is int and 1 <= f["bytes"] < 10**18
        and (name.endswith(".csi") or (
            isinstance(f["contigs"], list) and 1 <= len(f["contigs"]) <= 20000
            and all(isinstance(c, str) and re.fullmatch(r"\S{1,200}", c) for c in f["contigs"])))
        for name, f in files.items()
    )


class VariantsDB:
    """The genome tables and the variant-set functions, kept in memory."""

    def __init__(self, storage, browser: dict[str, bytes]):
        self.storage = storage
        roles = {"fasta": "genome.fa.gz", "fasta_fai": "genome.fa.gz.fai",
                 "fasta_gzi": "genome.fa.gz.gzi"}
        self.base = FakeClient({
            "genome_references": [{"id": 1, "name": GENOME}],
            "genome_reference_versions": [{"id": 101, "genome_id": 1, "version": 1,
                                           "status": "ready", "withdrawn_reason": None}],
            "genome_browser_builds": [{
                "id": 7, "version_id": 101, "build": 1, "status": "ready",
                "folder": BUILD_FOLDER,
                "files": {role: {"sha256": sha(browser[name]), "bytes": len(browser[name])}
                          for role, name in roles.items()},
            }],
            "genome_variant_sets": [],
            "genome_variant_samples": [],
            "accessions": [{"id": 1, "name": "BTx623"}, {"id": 2, "name": "RTx430"}],
        })
        self.sets = self.base.tables["genome_variant_sets"]
        self.samples = self.base.tables["genome_variant_samples"]
        self.calls: list[tuple[str, dict]] = []
        self.fail: dict[str, list[BaseException]] = {}
        self.lose_answer: dict[str, int] = {}

    def table(self, name):
        return self.base.table(name)

    def rpc(self, name, args):
        def run():
            self.calls.append((name, args))
            if self.fail.get(name):
                raise self.fail[name].pop(0)
            result = getattr(self, name)(**args)
            if self.lose_answer.get(name, 0) > 0:
                self.lose_answer[name] -= 1
                raise httpx.ReadTimeout("the answer was lost")
            return result

        return _Call(run)

    def called(self, name):
        return [a for n, a in self.calls if n == name]

    def add_set(self, status, name="panel", created_by=ME):
        number = len(self.sets) + 1
        row = {"id": 30 + number, "version_id": 101, "set_number": number, "name": name,
               "status": status, "folder": f"{GENOME}/v1/variants/s{number}",
               "created_by": created_by, "files": None, "sample_count": None,
               "variant_count": None, "filters": {}, "citation": None, "doi": None,
               "withdrawn_reason": None}
        self.sets.append(row)
        return row

    def _own(self, set_id):
        row = next((s for s in self.sets if s["id"] == set_id), None)
        if row is None:
            raise refusal(f"no variant set {set_id}")
        if row["created_by"] != ME:
            raise refusal(f"variant set {set_id} was started by someone else", "42501")
        return row

    def _uploading(self, set_id):
        row = self._own(set_id)
        if row["status"] != "uploading":
            raise refusal(f"variant set {set_id} is {row['status']}, not uploading", "55000")
        return row

    def start_genome_variant_set(self, p_version_id, p_name, p_filters, p_cli_version,
                                 p_description, p_citation, p_doi, p_source_url):
        if not isinstance(p_filters, dict):
            raise refusal("filters must be a JSON object")
        if any(s["name"].lower() == p_name.lower() and s["status"] in ("uploading", "ready")
               for s in self.sets):
            raise refusal(f"genome version {p_version_id} already has a variant set named "
                          f"{p_name}", "55000")
        row = self.add_set("uploading", name=p_name)
        row.update(filters=p_filters, cli_version=p_cli_version, description=p_description,
                   citation=p_citation, doi=p_doi, source_url=p_source_url)
        return [{"variant_set_id": row["id"], "set_number": row["set_number"],
                 "folder": row["folder"]}]

    def add_genome_variant_samples(self, p_set_id, p_samples):
        self._uploading(p_set_id)
        if not isinstance(p_samples, list) or not 1 <= len(p_samples) <= 5000:
            raise refusal("send 1 to 5000 samples at a time, as a JSON array")
        names = [s.get("sample_name") for s in p_samples]
        repeated = sorted({n for n in names if n is not None and names.count(n) > 1})
        if repeated:
            raise refusal(f"sample {repeated[0]} appears more than once")
        known = {a["name"]: a["id"] for a in self.base.tables["accessions"]}
        unknown = sorted({s["accession"] for s in p_samples
                          if s.get("accession") is not None and s["accession"] not in known})
        if unknown:
            raise refusal(f"no accession named {unknown[0]}")
        held = {s["sample_name"]: s for s in self.samples if s["variant_set_id"] == p_set_id}
        added = 0
        for sample in p_samples:
            accession_id = known.get(sample.get("accession"))
            if sample["sample_name"] in held:
                if held[sample["sample_name"]]["accession_id"] != accession_id:
                    raise refusal(f"sample {sample['sample_name']} was already added to variant "
                                  f"set {p_set_id} with a different accession", "23505")
                continue
            self.samples.append({"variant_set_id": p_set_id,
                                 "sample_name": sample["sample_name"],
                                 "accession_id": accession_id})
            added += 1
        return added

    def finish_genome_variant_set(self, p_set_id, p_files, p_sample_count, p_variant_count):
        row = self._uploading(p_set_id)
        if not files_ok(p_files):
            raise refusal("a variant set records each VCF piece and its .csi, numbered from "
                          "variants.0001, each with a 64 lowercase hex sha256 and a positive "
                          "bytes")
        for name in sorted(p_files):
            stored = self.storage.objects.get(f"genome-references/{row['folder']}/{name}")
            if stored is None:
                raise refusal(f"{row['folder']}/{name} has not been uploaded")
            if len(stored) != p_files[name]["bytes"]:
                raise refusal(f"{row['folder']}/{name} is {len(stored)} bytes in storage, not "
                              f"{p_files[name]['bytes']}")
        prefix = f"genome-references/{row['folder']}/"
        stray = sorted(k[len(prefix):] for k in self.storage.objects
                       if k.startswith(prefix) and k[len(prefix):] not in p_files)
        if stray:
            raise refusal(f"{row['folder']}/{stray[0]} is stored but not recorded")
        if type(p_variant_count) is not int or p_variant_count < 1:
            raise refusal("a variant set records at least one variant")
        held = sum(1 for s in self.samples if s["variant_set_id"] == p_set_id)
        if p_sample_count != held:
            raise refusal(f"variant set {p_set_id} holds {held} samples, not {p_sample_count}")
        row.update(status="ready", files=p_files, sample_count=held,
                   variant_count=p_variant_count)
        return row["set_number"]

    def abandon_genome_variant_set(self, p_set_id):
        row = self._own(p_set_id)
        if row["status"] == "abandoned":
            return False
        if row["status"] != "uploading":
            raise refusal(f"variant set {p_set_id} is {row['status']}, not uploading", "55000")
        row["status"] = "abandoned"
        self.samples[:] = [s for s in self.samples if s["variant_set_id"] != p_set_id]
        return True


def stock(env, storage, tmp_path) -> VariantsDB:
    """Sign the command in to a VariantsDB, with the browser build's files in storage."""
    folder = tmp_path / "browser"
    folder.mkdir()
    browser = browser_files(folder)
    for name, data in browser.items():
        storage.objects[f"genome-references/{BUILD_FOLDER}/{name}"] = data
    env["client"] = VariantsDB(storage, browser)
    return env["client"]


def vcf_bytes(records, samples=("S1", "S2", "S3", "S4")) -> bytes:
    head = ("##fileformat=VCFv4.2\n"
            '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n'
            "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\t"
            + "\t".join(samples) + "\n")
    return gzip.compress((head + "".join(r + "\n" for r in records)).encode())


def site(chrom, pos, gts, alt="T", flt="PASS"):
    ref = (CHR1 if chrom == "Chr1" else CHR2)[pos - 1]
    return "\t".join([chrom, str(pos), ".", ref, alt, "50", flt, ".", "GT", *gts])


def run_upload(*args):
    return CliRunner().invoke(cli, ["genome", "variants", "upload", *args])


def is_piece(name: str) -> bool:
    return _PIECE.fullmatch(name) is not None
