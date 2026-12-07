"""Reading a population VCF once and writing the filtered, indexed pieces Bloom stores.

Each input is streamed line by line, so a VCF of any size uses little memory. Only the genotype
call (GT) of each sample is kept; the other per-sample fields (depths, likelihoods) are dropped.
A site is kept when it passes the filters: its FILTER is PASS (or `.`), its minor allele is
carried by at least `min_maf` of the called allele copies, and at most `max_missing` of its
allele copies are uncalled. Allele frequencies are counted after the samples are cut to
`keep`. Kept sites go into bgzip pieces of about PIECE_BYTES, each with a .csi index, and each
piece's contigs are listed so a reader fetches only the pieces it needs.

Everything is checked against the genome version while it is read: every contig the VCF names is
one of the genome's, with the same length; records are sorted by position within each contig
and each contig comes in one run; and the REF allele of the first REF_CHECKS records of each
contig matches the genome's sequence, so a VCF made on another assembly is refused.
"""

from __future__ import annotations

import gzip
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator

from .. import _files

# Pieces are cut once they pass this many compressed bytes: well under the bucket's limit, and
# small enough that a reader's first fetch of one is quick.
PIECE_BYTES = 200 * 1024 * 1024
MAX_PIECES = 9999
# How many records of each contig have their REF checked against the genome.
REF_CHECKS = 1000
# More than this share of checked REF alleles differing means another assembly; judged once this
# many are checked, and again at the end.
REF_MISMATCH_SHARE = 0.01
REF_JUDGE_AFTER = 200
GT_HEADER = b'##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n'
# Every per-sample field after the first (GT): ":" and what follows, up to the next tab.
AFTER_GT = re.compile(rb":[^\t\n]*")
GT_SPLIT = re.compile(rb"[/|\t\n]")
DIGITS = [str(d).encode() for d in range(10)]
PASSING = (b"PASS", b".")


class VcfProblem(ValueError):
    """A VCF Bloom can't store as it is; nothing was sent."""


@dataclass(frozen=True)
class Filters:
    pass_only: bool = True
    min_maf: float | None = 0.05
    max_missing: float | None = 0.2
    keep: tuple[str, ...] | None = None

    def record(self) -> dict:
        """What the set records about how it was made."""
        return {"genotypes": "GT only", "pass_only": self.pass_only, "min_maf": self.min_maf,
                "max_missing": self.max_missing,
                "samples": "all" if self.keep is None else len(self.keep)}


@dataclass
class Contig:
    read: int = 0
    kept: int = 0
    ref_checked: int = 0
    ref_differs: int = 0


@dataclass
class Written:
    pieces: list[Path]
    # Each piece's contigs, in order.
    piece_contigs: list[list[str]]
    samples: list[str]
    contigs: dict[str, Contig]
    # REF alleles that differ from the genome, as "contig:position REF/genome", a few.
    ref_examples: list[str] = field(default_factory=list)

    @property
    def kept(self) -> int:
        return sum(c.kept for c in self.contigs.values())


def _open(path: Path):
    try:
        return gzip.open(path, "rb") if _files.is_gzipped(path) else path.open("rb")
    except OSError as exc:
        raise VcfProblem(f"{path.name} could not be read: {exc}") from exc


def _header(path: Path) -> tuple[list[bytes], list[str]]:
    """The `##` lines and the sample names of one VCF."""
    meta: list[bytes] = []
    with _open(path) as fh:
        for line in fh:
            if line.startswith(b"##"):
                meta.append(line if line.endswith(b"\n") else line + b"\n")
            elif line.startswith(b"#CHROM"):
                columns = line.rstrip(b"\r\n").decode("utf-8", "replace").split("\t")
                if columns[8:9] != ["FORMAT"] or len(columns) < 10:
                    raise VcfProblem(f"{path.name} has no samples: its #CHROM line has no "
                                     "FORMAT column and sample names")
                return meta, columns[9:]
            else:
                break
    raise VcfProblem(f"{path.name} is not a VCF: it has no #CHROM line")


_CONTIG = re.compile(rb"^##contig=<ID=([^,>]+)(?:,.*?length=(\d+))?")


def _check_contig_lines(meta: list[bytes], lengths: dict[str, int], name: str) -> None:
    for line in meta:
        found = _CONTIG.match(line)
        if found is None:
            continue
        contig = found[1].decode("utf-8", "replace")
        if contig not in lengths:
            raise VcfProblem(f"{name} names contig {contig!r}, which the genome doesn't have")
        if found[2] is not None and int(found[2]) != lengths[contig]:
            raise VcfProblem(f"{name} gives contig {contig!r} {int(found[2]):,} bases; the "
                             f"genome's has {lengths[contig]:,}")


def merged_header(paths: list[Path], lengths: dict[str, int], filters: Filters
                  ) -> tuple[bytes, list[str]]:
    """The pieces' header and the samples kept: every input's `##` lines once (but only GT of
    the FORMAT lines, and the genome's own contig lines), then the #CHROM line."""
    lines: list[bytes] = [b"##fileformat=VCFv4.2\n"]
    samples: list[str] | None = None
    for path in paths:
        meta, names = _header(path)
        _check_contig_lines(meta, lengths, path.name)
        if samples is None:
            samples = names
        elif names != samples:
            raise VcfProblem(f"{path.name} has different samples from {paths[0].name}; every "
                             "file of a set must hold the same samples in the same order")
        for line in meta:
            if (line.startswith((b"##fileformat", b"##contig", b"##FORMAT"))
                    or line in lines):
                continue
            lines.append(line)
    assert samples is not None
    kept = samples if filters.keep is None else list(filters.keep)
    missing = [s for s in kept if s not in samples]
    if missing:
        raise VcfProblem(f"samples to keep that the VCF doesn't have: {', '.join(missing[:5])}")
    lines.append(GT_HEADER)
    lines += [f"##contig=<ID={c},length={n}>\n".encode() for c, n in lengths.items()]
    lines.append(f"##bloom_filters={json.dumps(filters.record(), sort_keys=True)}\n".encode())
    chrom = "\t".join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT",
                       *kept])
    return b"".join(lines) + chrom.encode() + b"\n", samples


def allele_counts(gts: bytes, alleles: int) -> tuple[list[int], int]:
    """Called copies of each allele, and uncalled copies, in a line's tab-joined GT fields."""
    if alleles <= 10:
        return [gts.count(DIGITS[a]) for a in range(alleles)], gts.count(b".")
    counts, missing = [0] * alleles, 0
    for token in GT_SPLIT.split(gts):
        if token == b".":
            missing += 1
        elif token:
            counts[int(token)] += 1
    return counts, missing


def passes(counts: list[int], missing: int, filters: Filters) -> bool:
    called = sum(counts)
    if filters.max_missing is not None:
        total = called + missing
        if total == 0 or missing / total > filters.max_missing:
            return False
    if filters.min_maf is not None:
        if called == 0 or 1 - max(counts) / called < filters.min_maf:
            return False
    return True


class _Pieces:
    """bgzip pieces under `out`, a new one started once the current passes PIECE_BYTES."""

    def __init__(self, out: Path, header: bytes):
        self.out, self.header = out, header
        self.paths: list[Path] = []
        self.contigs: list[list[str]] = []
        self.current = None

    def write(self, contig: str, line: bytes) -> None:
        # tell() is a virtual offset: its top bits are the compressed bytes flushed so far.
        if self.current is None or (self.current.tell() >> 16) >= PIECE_BYTES:
            self._next()
        if not self.contigs[-1] or self.contigs[-1][-1] != contig:
            self.contigs[-1].append(contig)
        self.current.write(line)

    def _next(self) -> None:
        from pysam.libcbgzf import BGZFile

        self.close()
        if len(self.paths) == MAX_PIECES:
            raise VcfProblem(f"the kept sites need more than {MAX_PIECES} pieces")
        path = self.out / f"variants.{len(self.paths) + 1:04d}.vcf.gz"
        self.paths.append(path)
        self.contigs.append([])
        self.current = BGZFile(str(path), "wb")
        self.current.write(self.header)

    def close(self) -> None:
        if self.current is not None:
            self.current.close()
            self.current = None


def _records(path: Path) -> Iterator[tuple[int, bytes]]:
    with _open(path) as fh:
        for number, line in enumerate(fh, 1):
            if line.startswith(b"#") or not line.strip():
                continue
            yield number, line if line.endswith(b"\n") else line + b"\n"


def write(paths: list[Path], lengths: dict[str, int], reference: Callable[[str, int, int], str],
          filters: Filters, out: Path) -> Written:
    """Filter every input, in order, into indexed pieces under `out`."""
    import pysam

    header, samples = merged_header(paths, lengths, filters)
    sites = _Sites(lengths, reference, filters,
                   None if filters.keep is None else [samples.index(s) for s in filters.keep])
    pieces = _Pieces(out, header)
    try:
        for path in paths:
            for number, line in _records(path):
                kept = sites.site(f"{path.name} line {number}", line)
                if kept is not None:
                    pieces.write(sites.last[0], kept)
    finally:
        pieces.close()
    sites.refs.judge(1)
    if not pieces.paths:
        raise VcfProblem("no site passes the filters")
    for piece in pieces.paths:
        pysam.tabix_index(str(piece), preset="vcf", csi=True, force=True,
                          index=f"{piece}.csi")
    return Written(pieces=pieces.paths, piece_contigs=pieces.contigs,
                   samples=list(filters.keep or samples),
                   contigs=sites.contigs, ref_examples=sites.refs.examples)


class _Sites:
    """Checks each record in turn and gives back the line to keep, or None."""

    def __init__(self, lengths, reference, filters: Filters, keep: list[int] | None):
        self.lengths, self.reference, self.filters, self.keep = lengths, reference, filters, keep
        self.contigs: dict[str, Contig] = {}
        self.refs = _RefCheck()
        self.last: tuple[str, int] | None = None

    def site(self, where: str, line: bytes) -> bytes | None:
        fields = line.split(b"\t", 9)
        if len(fields) < 10:
            raise VcfProblem(f"{where} has {len(fields)} columns, not at least 10")
        chrom, pos_text, _, ref, alt, _, flt, _, fmt, gts = fields
        stats = self._placed(where, chrom.decode("utf-8", "replace"), int(pos_text), ref)
        if not fmt.startswith(b"GT") or fmt[2:3] not in (b"", b":"):
            raise VcfProblem(f"{where}: FORMAT {fmt.decode('utf-8', 'replace')} doesn't start "
                             "with GT")
        if fmt != b"GT":
            gts = AFTER_GT.sub(b"", gts)
        if self.keep is not None:
            columns = gts.rstrip(b"\n").split(b"\t")
            gts = b"\t".join(columns[i] for i in self.keep) + b"\n"
        if self.filters.pass_only and flt not in PASSING:
            return None
        alleles = 1 if alt == b"." else alt.count(b",") + 2
        if not passes(*allele_counts(gts, alleles), self.filters):
            return None
        stats.kept += 1
        return b"\t".join((*fields[:8], b"GT", gts))

    def _placed(self, where: str, contig: str, pos: int, ref: bytes) -> Contig:
        """The record's contig, checked for its place and (early in the contig) its REF."""
        if contig not in self.lengths:
            raise VcfProblem(f"{where}: contig {contig!r} isn't in the genome")
        if self.last is None or self.last[0] != contig:
            if contig in self.contigs:
                raise VcfProblem(f"{where}: {contig} comes back after another contig; sort the "
                                 "VCF first")
            self.contigs[contig] = Contig()
        elif pos < self.last[1]:
            raise VcfProblem(f"{where}: {contig}:{pos} comes after {contig}:{self.last[1]}; "
                             "sort the VCF first")
        self.last = (contig, pos)
        stats = self.contigs[contig]
        stats.read += 1
        if stats.ref_checked < REF_CHECKS:
            stats.ref_checked += 1
            genome = self.reference(contig, pos - 1, pos - 1 + len(ref)).upper()
            if not self.refs.check(contig, pos, ref.decode("ascii", "replace").upper(), genome):
                stats.ref_differs += 1
        return stats


class _RefCheck:
    """REF alleles checked against the genome; refuses once too many differ."""

    def __init__(self):
        self.checked = self.differs = 0
        self.examples: list[str] = []

    def check(self, contig: str, pos: int, ref: str, genome: str) -> bool:
        """Whether the REF matches; refuses once enough are checked and too many differ."""
        self.checked += 1
        same = ref == genome
        if not same:
            self.differs += 1
            if len(self.examples) < 5:
                self.examples.append(f"{contig}:{pos} {ref}/{genome}")
        self.judge(REF_JUDGE_AFTER)
        return same

    def judge(self, least: int) -> None:
        """Refuse when at least `least` are checked and more than the share differ."""
        if self.checked >= least and self.differs / self.checked > REF_MISMATCH_SHARE:
            raise VcfProblem(
                f"{self.differs:,} of {self.checked:,} REF alleles checked differ from the "
                f"genome (e.g. {', '.join(self.examples)}); the VCF was made on another "
                "assembly"
            )
