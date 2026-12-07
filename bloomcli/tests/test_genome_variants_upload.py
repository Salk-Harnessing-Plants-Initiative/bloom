"""bloomctl genome variants upload|list|download — end to end, against fake storage and the
variant-set functions in genome_variants_fake, which make the migrations' checks."""

import pytest

pytest.importorskip("pysam")

from click.testing import CliRunner  # noqa: E402
from genome_browser_fake import refusal  # noqa: E402
from genome_variants_fake import (  # noqa: E402
    GENOME,
    ME,
    is_piece,
    run_upload,
    sha,
    site,
    stock,
    vcf_bytes,
)

from bloomctl import __version__  # noqa: E402
from bloomctl.cli import cli  # noqa: E402

EXACT = f"{GENOME}.v1"
FOLDER = f"{GENOME}/v1/variants/s1"
RECORDS = [site("Chr1", 2, ["0/0", "0/1", "1/1", "0/0"]),
           site("Chr1", 6, ["0/0", "0/0", "0/0", "0/0"]),
           site("Chr2", 3, ["0/1", "0/1", "0/0", "./."], flt="LowQual")]


@pytest.fixture
def db(env, storage, tmp_path):
    return stock(env, storage, tmp_path)


@pytest.fixture
def vcf(tmp_path):
    path = tmp_path / "chr.vcf.gz"
    path.write_bytes(vcf_bytes(RECORDS))
    return path


def _stored(storage, folder=FOLDER):
    prefix = f"genome-references/{folder}/"
    return {k[len(prefix):]: v for k, v in storage.objects.items() if k.startswith(prefix)}


# --- a set that loads ---------------------------------------------------------------------


def test_a_vcf_is_filtered_uploaded_and_finished(db, storage, vcf):
    result = run_upload(EXACT, str(vcf), "--name", "Sorghum panel", "--doi", "10.1111/tpj.1")
    assert result.exit_code == 0, result.output
    assert result.stdout == (f"{EXACT} variant set s1 (id 31): Sorghum panel, 4 samples, "
                             "1 variants, 1 piece(s)\n")
    stored = _stored(storage)
    assert set(stored) == {"variants.0001.vcf.gz", "variants.0001.vcf.gz.csi"}
    (finish,) = db.called("finish_genome_variant_set")
    expected = {n: {"sha256": sha(d), "bytes": len(d)} for n, d in stored.items()}
    expected["variants.0001.vcf.gz"]["contigs"] = ["Chr1"]
    assert finish["p_files"] == expected
    assert (finish["p_sample_count"], finish["p_variant_count"]) == (4, 1)
    assert db.sets[0]["status"] == "ready"


def test_the_set_records_its_filters_source_and_cli_version(db, vcf):
    run_upload(EXACT, str(vcf), "--name", "p", "--citation", "Smith 2026", "--min-maf", "0.1")
    (start,) = db.called("start_genome_variant_set")
    assert start["p_filters"] == {"genotypes": "GT only", "pass_only": True, "min_maf": 0.1,
                                  "max_missing": 0.2, "samples": "all"}
    assert (start["p_cli_version"], start["p_citation"], start["p_doi"]) == (
        __version__, "Smith 2026", None)


def test_samples_carry_their_accessions(db, vcf, tmp_path):
    tsv = tmp_path / "acc.tsv"
    tsv.write_text("sample\taccession\nS1\tBTx623\nS3\tRTx430\n")
    assert run_upload(EXACT, str(vcf), "--name", "p", "--accessions", str(tsv)).exit_code == 0
    assert {s["sample_name"]: s["accession_id"] for s in db.samples} == {
        "S1": 1, "S2": None, "S3": 2, "S4": None}


def test_kept_samples_only(db, vcf, tmp_path):
    keep = tmp_path / "keep.txt"
    keep.write_text("S2\nS3\n")
    result = run_upload(EXACT, str(vcf), "--name", "p", "--keep-samples", str(keep))
    assert result.exit_code == 0, result.output
    assert sorted(s["sample_name"] for s in db.samples) == ["S2", "S3"]
    assert db.called("start_genome_variant_set")[0]["p_filters"]["samples"] == 2


def test_a_dry_run_reports_and_sends_nothing(db, storage, vcf):
    result = run_upload(EXACT, str(vcf), "--name", "p", "--dry-run")
    assert result.exit_code == 0, result.output
    assert "Chr1: 1 of 2 sites kept" in result.stderr
    assert "Would store 1 sites of 4 samples (0 linked to accessions) in 1 piece(s)" \
        in result.stderr
    assert db.calls == [] and _stored(storage) == {}


def test_a_dry_run_needs_no_writer(db, vcf, env):
    env["role"] = "bloom_user"
    assert run_upload(EXACT, str(vcf), "--name", "p", "--dry-run").exit_code == 0


def test_all_sites(db, vcf):
    assert run_upload(EXACT, str(vcf), "--name", "p", "--all-sites").exit_code == 0
    assert db.called("finish_genome_variant_set")[0]["p_variant_count"] == 3


def test_a_batch_that_fails_in_passing_is_sent_again(db, vcf):
    db.fail["add_genome_variant_samples"] = [refusal("bad gateway", "502")]
    assert run_upload(EXACT, str(vcf), "--name", "p").exit_code == 0
    assert len(db.called("add_genome_variant_samples")) == 2


# --- refusals ------------------------------------------------------------------------------


def test_a_reader_cannot_load(db, vcf, env):
    env["role"] = "bloom_user"
    result = run_upload(EXACT, str(vcf), "--name", "p")
    assert result.exit_code == 1 and "needs a writer" in result.output


def test_an_unknown_accession_stops_before_anything(db, vcf, tmp_path):
    tsv = tmp_path / "acc.tsv"
    tsv.write_text("sample\taccession\nS1\tNoSuchLine\n")
    result = run_upload(EXACT, str(vcf), "--name", "p", "--accessions", str(tsv))
    assert result.exit_code == 3 and "no accession named NoSuchLine" in result.output
    assert db.calls == []


def test_an_accession_map_naming_a_missing_sample_is_refused(db, vcf, tmp_path):
    tsv = tmp_path / "acc.tsv"
    tsv.write_text("sample\taccession\nS9\tBTx623\n")
    result = run_upload(EXACT, str(vcf), "--name", "p", "--accessions", str(tsv))
    assert result.exit_code == 3 and "doesn't keep: S9" in result.output


def test_a_bad_accession_file_is_refused(db, vcf, tmp_path):
    tsv = tmp_path / "acc.tsv"
    tsv.write_text("S1\tBTx623\n")
    result = run_upload(EXACT, str(vcf), "--name", "p", "--accessions", str(tsv))
    assert result.exit_code == 3 and "header line" in result.output


def test_a_vcf_on_another_genome_is_refused(db, tmp_path):
    path = tmp_path / "other.vcf.gz"
    path.write_bytes(vcf_bytes([site("Chr9", 2, ["0/1"] * 4)]))
    result = run_upload(EXACT, str(path), "--name", "p")
    assert result.exit_code == 3 and "isn't in the genome" in result.output
    assert db.called("start_genome_variant_set") == []


def test_a_version_without_a_browser_build_is_refused(db, vcf):
    db.base.tables["genome_browser_builds"].clear()
    result = run_upload(EXACT, str(vcf), "--name", "p")
    assert result.exit_code == 3 and "bloomctl genome index" in result.output


def test_a_name_a_ready_set_holds_is_refused(db, vcf):
    db.add_set("ready", name="Panel")
    result = run_upload(EXACT, str(vcf), "--name", "panel")
    assert result.exit_code == 3 and "already has variant set s1" in result.output


def test_an_unfinished_set_of_the_name_waits_or_is_replaced(db, vcf):
    db.add_set("uploading", name="p")
    result = run_upload(EXACT, str(vcf), "--name", "p")
    assert result.exit_code == 4 and "--replace-unfinished" in result.output
    result = run_upload(EXACT, str(vcf), "--name", "p", "--replace-unfinished")
    assert result.exit_code == 0, result.output
    assert [s["status"] for s in db.sets] == ["abandoned", "ready"]


def test_a_failed_finish_abandons_the_set(db, vcf):
    db.fail["finish_genome_variant_set"] = [refusal("variant set 31 holds 3 samples, not 4")]
    result = run_upload(EXACT, str(vcf), "--name", "p")
    assert result.exit_code == 3
    assert db.sets[0]["status"] == "abandoned" and db.samples == []
    assert "was abandoned" in result.output


def test_a_finish_whose_answer_was_lost_is_not_abandoned(db, vcf):
    db.lose_answer["finish_genome_variant_set"] = 1
    result = run_upload(EXACT, str(vcf), "--name", "p")
    assert db.sets[0]["status"] == "ready"
    assert db.called("abandon_genome_variant_set") == []
    assert result.exit_code == 0 and result.stdout.startswith(f"{EXACT} variant set s1 ")


# --- list and download ---------------------------------------------------------------------


def test_list_shows_each_set(db, vcf):
    run_upload(EXACT, str(vcf), "--name", "Sorghum panel", "--doi", "10.1111/tpj.1")
    db.add_set("uploading", name="next")
    result = CliRunner().invoke(cli, ["genome", "variants", "list", GENOME])
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [
        f"{EXACT}\ts1\tready\t4 samples, 1 variants\tSorghum panel\t"
        "PASS, MAF >= 0.05, missing <= 0.2\tdoi:10.1111/tpj.1",
        f"{EXACT}\ts2\tuploading\t-\tnext\tall sites",
    ]


def test_download_writes_the_checked_pieces_and_samples(db, storage, vcf, tmp_path):
    tsv = tmp_path / "acc.tsv"
    tsv.write_text("sample\taccession\nS1\tBTx623\n")
    run_upload(EXACT, str(vcf), "--name", "p", "--accessions", str(tsv))
    to = tmp_path / "got"
    args = ["genome", "variants", "download", EXACT, "--set", "1", "--to", str(to)]
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 0, result.output
    assert {p.name for p in to.iterdir()} == {"variants.0001.vcf.gz", "variants.0001.vcf.gz.csi",
                                              "samples.tsv"}
    assert (to / "samples.tsv").read_text() == "sample\taccession\nS1\tBTx623\nS2\t\nS3\t\nS4\t\n"
    assert all(is_piece(p.name) for p in to.iterdir() if p.name != "samples.tsv")
    again = CliRunner().invoke(cli, args)
    assert again.exit_code == 0 and "already in place; kept" in again.output


def test_download_refuses_to_overwrite_a_different_file(db, vcf, tmp_path):
    run_upload(EXACT, str(vcf), "--name", "p")
    to = tmp_path / "got"
    to.mkdir()
    (to / "variants.0001.vcf.gz").write_bytes(b"other")
    result = CliRunner().invoke(cli, ["genome", "variants", "download", EXACT, "--set", "1",
                                      "--to", str(to)])
    assert result.exit_code == 3 and "nothing was overwritten" in result.output
    assert (to / "variants.0001.vcf.gz").read_bytes() == b"other"


def test_download_of_a_set_that_is_not_ready(db):
    db.add_set("uploading", created_by=ME)
    result = CliRunner().invoke(cli, ["genome", "variants", "download", EXACT, "--set", "1"])
    assert result.exit_code == 3 and "no ready variant set s1 (uploading)" in result.output
