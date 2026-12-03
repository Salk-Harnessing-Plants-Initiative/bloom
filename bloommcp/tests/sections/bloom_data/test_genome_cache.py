"""The genome cache checks a cached build against Bloom's record every time, and remembers
and logs a failed fetch instead of downloading again on every call."""

from __future__ import annotations

import json
import logging

from genome_tools_data import FOLDER, refused

from bloom_mcp.data_access import genome_cache
from bloom_mcp.sections.bloom_data.genome_region import genome_region


def _downloads(storage) -> int:
    return len([c for c in storage.calls if c[0] == "download"])


def test_the_marker_records_each_file_s_checksum(genome):
    genome_region({"genome": "tiny"})
    marker = json.loads((genome_cache.build_dir(5) / "verified").read_text())
    assert set(marker["files"]) == set(genome_cache.ROLES)
    assert len(marker["files"]["fasta"]["sha256"]) == 64


def test_a_cached_build_whose_record_changed_is_fetched_again(genome):
    db, storage = genome
    genome_region({"genome": "tiny"})
    # As after a database reset: the same build id now records other files.
    db.tables["genome_browser_builds"][0]["files"]["fasta_fai"]["sha256"] = "0" * 64
    assert "genome.fa.gz.fai doesn't match" in refused(
        genome_region, {"genome": "tiny"}
    )
    assert _downloads(storage) > 5


def test_an_old_plain_marker_is_not_trusted(genome):
    _, storage = genome
    folder = genome_cache.build_dir(5)
    folder.mkdir(parents=True)
    (folder / "verified").write_text("ok\n")
    genome_region({"genome": "tiny"})
    assert _downloads(storage) == 5


def test_a_failed_fetch_is_logged_and_not_retried_at_once(genome, caplog):
    _, storage = genome
    storage.files[("genome-references", f"{FOLDER}/genes.gff3.gz.tbi")] += b"x"
    with caplog.at_level(logging.WARNING, logger=genome_cache.__name__):
        first = refused(genome_region, {"genome": "tiny"})
    tried = _downloads(storage)
    second = refused(genome_region, {"genome": "tiny"})
    assert first == second and _downloads(storage) == tried
    assert "build 5" in caplog.text and "genes.gff3.gz.tbi" in caplog.text
    assert "the Bloom team" in first


def test_a_failed_fetch_is_retried_after_a_while(genome, monkeypatch):
    _, storage = genome
    storage.files[("genome-references", f"{FOLDER}/genes.gff3.gz.tbi")] += b"x"
    refused(genome_region, {"genome": "tiny"})
    tried = _downloads(storage)
    monkeypatch.setattr(genome_cache, "RETRY_AFTER_SECONDS", 0.0)
    refused(genome_region, {"genome": "tiny"})
    assert _downloads(storage) > tried


def test_a_full_cache_asks_for_the_bloom_team_not_a_retry(genome, monkeypatch):
    monkeypatch.setattr(genome_cache, "MAX_CACHE_BYTES", 1)
    message = refused(genome_region, {"genome": "tiny"})
    assert "cache is full" in message and "Try again" not in message
