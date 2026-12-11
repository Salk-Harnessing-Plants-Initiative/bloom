"""Tests for argo/scrna/fastq_qc/fastq_qc.py on small made-up FASTQs.

The full QC pass reads every read of every file; it must keep only the R1 barcodes it uses,
or a real sample (100M+ reads) runs out of memory.
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

QC_DIR = Path(__file__).resolve().parents[2] / "argo/scrna/fastq_qc"
SCRIPT = QC_DIR / "fastq_qc.py"

spec = importlib.util.spec_from_file_location("fastq_qc", SCRIPT)
fastq_qc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fastq_qc)

BARCODE = "AAACCCAAGAAACACT"


def write_fastq(path: Path, reads: int, length: int, prefix: str = "") -> Path:
    body = prefix + "C" * (length - len(prefix))
    with gzip.open(path, "wt") as f:
        for n in range(reads):
            f.write(f"@r{n}\n{body}\n+\n{'I' * length}\n")
    return path


def test_a_full_pass_counts_every_read_but_keeps_only_the_barcodes_asked_for(tmp_path):
    path = write_fastq(tmp_path / "s_S1_L001_R1_001.fastq.gz", 5000, 28, BARCODE)
    stats, barcodes = fastq_qc.read_stats(str(path), None, keep_barcodes=100)
    assert stats["reads"] == 5000
    assert len(barcodes) == 100
    assert barcodes[0] == BARCODE


def test_files_other_than_r1_keep_no_barcodes(tmp_path):
    path = write_fastq(tmp_path / "s_S1_L001_R2_001.fastq.gz", 3000, 91)
    stats, barcodes = fastq_qc.read_stats(str(path), None)
    assert stats == {"reads": 3000, "min_len": 91, "max_len": 91, "mean_len": 91.0}
    assert barcodes == []


def test_a_quick_pass_stops_at_the_sample(tmp_path):
    path = write_fastq(tmp_path / "s_S1_L001_R1_001.fastq.gz", 3000, 28, BARCODE)
    stats, barcodes = fastq_qc.read_stats(str(path), 200, keep_barcodes=200)
    assert stats["reads"] == 200
    assert len(barcodes) == 200


@pytest.fixture
def whitelists(tmp_path):
    folder = tmp_path / "barcodes"
    folder.mkdir()
    for whitelist in fastq_qc.WHITELISTS:
        path = folder / whitelist["file"]
        text = (
            f"{BARCODE}\n"
            if whitelist["file"].startswith("3M-february-2018")
            else "GGGGGGGGGGGGGGGG\n"
        )
        if path.suffix == ".gz":
            with gzip.open(path, "wt") as f:
                f.write(text)
        else:
            path.write_text(text)
    return folder


def run_qc(fastqs: Path, whitelists: Path, out: Path, *extra: str) -> dict:
    """The run's summary; QC exits non-zero when it finds a problem, which the summary lists."""
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--fastq-dir",
            str(fastqs),
            "--whitelist-dir",
            str(whitelists),
            "--out-dir",
            str(out),
            *extra,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    summary = json.loads((out / "qc_summary.json").read_text())
    assert result.returncode == (0 if summary["passed"] else 1), result.stderr
    return summary


def test_the_full_pass_counts_both_lanes_and_guesses_from_the_first_r1_barcodes(
    tmp_path, whitelists
):
    fastqs = tmp_path / "fastq"
    fastqs.mkdir()
    for lane, reads in (("L001", 300), ("L002", 400)):
        write_fastq(fastqs / f"s_S1_{lane}_R1_001.fastq.gz", reads, 28, BARCODE)
        write_fastq(fastqs / f"s_S1_{lane}_R2_001.fastq.gz", reads, 91)
        write_fastq(fastqs / f"s_S1_{lane}_I1_001.fastq.gz", reads, 8)
    summary = run_qc(fastqs, whitelists, tmp_path / "out", "--sample-reads", "500")
    assert summary["read_pairs"] == 700
    assert summary["chemistry_guess"]["chemistry"] == "SC3Pv3-polyA"
    assert summary["whitelist_scores"][0]["share_of_barcodes"] == 1.0
    assert summary["passed"], summary["problems"]


def test_a_lane_with_mismatched_read_counts_is_a_problem(tmp_path, whitelists):
    fastqs = tmp_path / "fastq"
    fastqs.mkdir()
    write_fastq(fastqs / "s_S1_L001_R1_001.fastq.gz", 100, 28, BARCODE)
    write_fastq(fastqs / "s_S1_L001_R2_001.fastq.gz", 90, 91)
    summary = run_qc(fastqs, whitelists, tmp_path / "out", "--sample-reads", "50")
    assert "lane 001: R1 has 100 reads but R2 has 90" in summary["problems"]


# --------------------------------------------------------------------------- #
# A chemistry the run names (a 10x Multiome RNA library: ARC-v1)
# --------------------------------------------------------------------------- #


def barcode_lists(tmp_path: Path, holding: str) -> Path:
    """Every list QC reads, with BARCODE only on the list named `holding`."""
    folder = tmp_path / "barcodes"
    folder.mkdir()
    for whitelist in fastq_qc.WHITELISTS:
        path = folder / whitelist["file"]
        text = f"{BARCODE}\n" if whitelist["file"] == holding else "GGGGGGGGGGGGGGGG\n"
        if path.suffix == ".gz":
            with gzip.open(path, "wt") as f:
                f.write(text)
        else:
            path.write_text(text)
    return folder


def one_lane(tmp_path: Path) -> Path:
    fastqs = tmp_path / "fastq"
    fastqs.mkdir()
    write_fastq(fastqs / "s_S1_L001_R1_001.fastq.gz", 100, 28, BARCODE)
    write_fastq(fastqs / "s_S1_L001_R2_001.fastq.gz", 100, 90)
    return fastqs


def test_multiome_reads_named_as_multiome_pass(tmp_path):
    lists = barcode_lists(tmp_path, "737K-arc-v1.txt.gz")
    summary = run_qc(one_lane(tmp_path), lists, tmp_path / "out", "--expect-chemistry", "ARC-v1")
    assert summary["passed"], summary["problems"]
    assert summary["chemistry_named"] == "ARC-v1"
    assert summary["chemistry_guess"]["chemistry"] == "ARC-v1"


def test_reads_off_the_named_list_fail_naming_the_choice_and_the_best_match(tmp_path):
    lists = barcode_lists(tmp_path, "3M-february-2018_TRU.txt.gz")
    summary = run_qc(one_lane(tmp_path), lists, tmp_path / "out", "--expect-chemistry", "ARC-v1")
    assert not summary["passed"]
    assert summary["problems"] == [
        "the run names ARC-v1 (Multiome GEX), but only 0% of barcodes are on its list; "
        "the reads match 3' v3/v3.1 (100%)"
    ]
    assert summary["chemistry_guess"] is None
    assert summary["warnings"] == []


def test_reads_on_no_list_say_so_rather_than_name_a_best_match(tmp_path):
    lists = barcode_lists(tmp_path, "none")
    summary = run_qc(one_lane(tmp_path), lists, tmp_path / "out", "--expect-chemistry", "ARC-v1")
    assert summary["problems"] == [
        "the run names ARC-v1 (Multiome GEX), but only 0% of barcodes are on its list; "
        "with no exact match, one base off is not counted"
    ]


def test_a_chemistry_without_a_list_is_a_problem(tmp_path):
    lists = barcode_lists(tmp_path, "737K-arc-v1.txt.gz")
    summary = run_qc(one_lane(tmp_path), lists, tmp_path / "out", "--expect-chemistry", "SFRP")
    assert summary["problems"] == ["no barcode list for the chemistry the run names (SFRP)"]


def test_without_a_named_chemistry_it_still_guesses(tmp_path):
    lists = barcode_lists(tmp_path, "3M-february-2018_TRU.txt.gz")
    summary = run_qc(one_lane(tmp_path), lists, tmp_path / "out", "--expect-chemistry", "")
    assert summary["passed"], summary["problems"]
    assert summary["chemistry_named"] is None
    assert summary["chemistry_guess"]["chemistry"] == "SC3Pv3-polyA"


def test_multiome_reads_not_named_as_multiome_fail_before_the_count(tmp_path):
    lists = barcode_lists(tmp_path, "737K-arc-v1.txt.gz")
    summary = run_qc(one_lane(tmp_path), lists, tmp_path / "out", "--expect-chemistry", "")
    assert not summary["passed"]
    assert summary["problems"] == [
        "the reads look like Multiome GEX (100% of barcodes), which Cell Ranger can't detect; "
        "start the run again with the library type set to 10x Multiome — RNA part"
    ]


# --------------------------------------------------------------------------- #
# A named chemistry on noisy reads: barcodes one base off, as Cell Ranger corrects
# --------------------------------------------------------------------------- #

ONE_OFF = ["T" + BARCODE[1:], BARCODE[:7] + "T" + BARCODE[8:], BARCODE[:15] + "G"]
TWO_OFF = "TT" + BARCODE[2:]
OFF_EVERY_LIST = "T" * 16
V3_BARCODE = "CCCCCCCCCCCCCCCC"


def reads_with(tmp_path: Path, barcodes: list[str], r1_length: int = 28) -> Path:
    """One lane whose R1 reads start with these barcodes, in order."""
    fastqs = tmp_path / "fastq"
    fastqs.mkdir()
    with gzip.open(fastqs / "s_S1_L001_R1_001.fastq.gz", "wt") as f:
        for n, bc in enumerate(barcodes):
            f.write(f"@r{n}\n{bc}{'C' * (r1_length - 16)}\n+\n{'I' * r1_length}\n")
    write_fastq(fastqs / "s_S1_L001_R2_001.fastq.gz", len(barcodes), 90)
    return fastqs


def lists_with(tmp_path: Path, entries: dict[str, str]) -> Path:
    """Every list QC reads; a list named in `entries` holds that barcode, the rest only G's."""
    folder = tmp_path / "barcodes"
    folder.mkdir()
    for whitelist in fastq_qc.WHITELISTS:
        path = folder / whitelist["file"]
        text = f"{entries.get(whitelist['file'], 'G' * 16)}\n"
        if path.suffix == ".gz":
            with gzip.open(path, "wt") as f:
                f.write(text)
        else:
            path.write_text(text)
    return folder


ARC_ONLY = {"737K-arc-v1.txt.gz": BARCODE}
ARC_AND_V3 = {"737K-arc-v1.txt.gz": BARCODE, "3M-february-2018_TRU.txt.gz": V3_BARCODE}


def named_arc(tmp_path: Path, barcodes: list[str], entries: dict[str, str], *extra: str) -> dict:
    return run_qc(reads_with(tmp_path, barcodes, *extra), lists_with(tmp_path, entries), tmp_path / "out",
                  "--expect-chemistry", "ARC-v1")


def test_one_base_off_counts_but_two_bases_off_does_not():
    barcodes = [BARCODE, *ONE_OFF, TWO_OFF, OFF_EVERY_LIST, "N" + BARCODE[1:]]
    assert fastq_qc.count_within_one_base(barcodes, {BARCODE}) == 5
    assert fastq_qc.count_within_one_base([], {BARCODE}) == 0


def test_a_noisy_run_of_the_named_kit_passes_with_a_warning(tmp_path):
    summary = named_arc(tmp_path, [BARCODE] * 12 + ONE_OFF * 7 + [OFF_EVERY_LIST] * 67, ARC_ONLY)
    assert summary["passed"], summary["problems"]
    assert summary["chemistry_guess"]["chemistry"] == "ARC-v1"
    assert summary["share_within_one_base"] == 0.33
    assert all("share_within_one_base" not in s for s in summary["whitelist_scores"])
    assert summary["warnings"] == [
        "only 12% of barcodes are exactly on the Multiome GEX list, but 33% are on it or one base off and "
        "no other list comes close, so R1 looks noisy: expect fewer cells, and UMI errors may inflate "
        "counts per cell"
    ]


def test_the_warning_is_printed(tmp_path):
    reads = reads_with(tmp_path, [BARCODE] * 12 + ONE_OFF * 7 + [OFF_EVERY_LIST] * 67)
    out = subprocess.run(
        [sys.executable, str(SCRIPT), "--fastq-dir", str(reads), "--whitelist-dir", str(lists_with(tmp_path, ARC_ONLY)),
         "--out-dir", str(tmp_path / "out"), "--expect-chemistry", "ARC-v1"],
        capture_output=True, text=True, check=True,
    ).stdout
    assert "WARNING: only 12% of barcodes are exactly on the Multiome GEX list" in out


def test_a_runner_up_exactly_ten_times_lower_passes(tmp_path):
    summary = named_arc(tmp_path, [BARCODE] * 20 + [V3_BARCODE] * 2 + [OFF_EVERY_LIST] * 78, ARC_AND_V3)
    assert summary["passed"], summary["problems"]
    assert summary["warnings"]


def test_a_runner_up_just_within_ten_times_fails_and_says_so(tmp_path):
    summary = named_arc(tmp_path, [BARCODE] * 19 + [V3_BARCODE] * 2 + [OFF_EVERY_LIST] * 79, ARC_AND_V3)
    assert not summary["passed"]
    assert summary["warnings"] == []
    assert summary["share_within_one_base"] is None
    assert summary["problems"] == [
        "the run names ARC-v1 (Multiome GEX), but only 19% of barcodes are on its list; 3' v3/v3.1 matches "
        "2.0%, so its list is not clearly the reads' (it needs 10x any other list)"
    ]


def test_exactly_a_tenth_within_one_base_passes(tmp_path):
    summary = named_arc(tmp_path, [BARCODE] * 4 + ONE_OFF * 2 + [OFF_EVERY_LIST] * 90, ARC_ONLY)
    assert summary["passed"], summary["problems"]
    assert summary["share_within_one_base"] == 0.1


def test_under_a_tenth_within_one_base_fails_and_says_so(tmp_path):
    summary = named_arc(tmp_path, [BARCODE] * 3 + ONE_OFF * 2 + [OFF_EVERY_LIST] * 91, ARC_ONLY)
    assert not summary["passed"]
    assert summary["warnings"] == []
    assert summary["share_within_one_base"] == 0.09
    assert summary["problems"] == [
        "the run names ARC-v1 (Multiome GEX), but only 3% of barcodes are on its list; 9% are on it or one "
        "base off, under the 10% a noisy run of the right kit needs"
    ]


def test_no_exact_match_fails_even_with_many_one_base_off(tmp_path):
    summary = named_arc(tmp_path, ONE_OFF * 17 + [OFF_EVERY_LIST] * 49, ARC_ONLY)
    assert not summary["passed"]
    assert summary["share_within_one_base"] is None
    assert summary["problems"] == [
        "the run names ARC-v1 (Multiome GEX), but only 0% of barcodes are on its list; "
        "with no exact match, one base off is not counted"
    ]


def test_a_noisy_run_with_short_r1_still_fails_on_length(tmp_path):
    summary = named_arc(tmp_path, [BARCODE] * 12 + ONE_OFF * 7 + [OFF_EVERY_LIST] * 67, ARC_ONLY, 26)
    assert summary["warnings"]
    assert summary["problems"] == ["shortest R1 is 26 bp but Multiome GEX needs 28 bp"]


def test_without_a_named_chemistry_a_noisy_run_still_fails(tmp_path):
    barcodes = [BARCODE] * 12 + ONE_OFF * 7 + [OFF_EVERY_LIST] * 67
    lists = lists_with(tmp_path, {"3M-february-2018_TRU.txt.gz": BARCODE})
    summary = run_qc(reads_with(tmp_path, barcodes), lists, tmp_path / "out")
    assert summary["problems"] == ["could not guess the chemistry: no barcode list matched half the reads"]
    assert summary["warnings"] == []
    assert summary["share_within_one_base"] is None


def test_every_lists_share_is_printed(tmp_path):
    lists = barcode_lists(tmp_path, "3M-february-2018_TRU.txt.gz")
    out = subprocess.run(
        [sys.executable, str(SCRIPT), "--fastq-dir", str(one_lane(tmp_path)),
         "--whitelist-dir", str(lists), "--out-dir", str(tmp_path / "out")],
        capture_output=True, text=True, check=False,
    ).stdout
    printed = [line for line in out.splitlines() if line.startswith("barcode list ")]
    assert len(printed) == len(fastq_qc.WHITELISTS)
    assert "barcode list 3M-february-2018_TRU.txt.gz (3' v3/v3.1): 100.0% of barcodes" in printed
    assert "barcode list 737K-arc-v1.txt.gz (Multiome GEX): 0.0% of barcodes" in printed
