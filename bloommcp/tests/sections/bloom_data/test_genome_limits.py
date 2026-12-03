"""The genome tools' caps, the newest build and version they pick, and their error paths."""

from __future__ import annotations

from genome_tools_data import FOLDER, HELIXER, VERSION_ID, refused

from bloom_mcp.data_access import genome_reads, json_files
from bloom_mcp.sections.bloom_data import gene_sequence as sequence_module
from bloom_mcp.sections.bloom_data import genome_region as region_module
from bloom_mcp.sections.bloom_data.gene_annotation import gene_annotation
from bloom_mcp.sections.bloom_data.gene_sequence import gene_sequence
from bloom_mcp.sections.bloom_data.genome_region import genome_region
from bloom_mcp.sections.bloom_data.list_tables import list_tables
from bloom_mcp.sections.bloom_data.read_json import read_json

# --- caps --------------------------------------------------------------------------------


def test_a_features_only_region_over_the_cap_is_refused(genome, monkeypatch):
    monkeypatch.setattr(region_module, "MAX_FEATURE_SPAN", 100)
    params = {"genome": "tiny", "contig": "chr1", "start": 1, "end": 101}
    message = refused(genome_region, dict(params, with_sequence=False))
    assert "at most 100 bases; this one is 101" in message


def test_features_past_the_cap_are_counted(genome, monkeypatch):
    monkeypatch.setattr(region_module, "MAX_FEATURES", 2)
    result = genome_region({"genome": "tiny", "contig": "chr1", "start": 1, "end": 300})
    assert len(result.features) == 2 and result.features_total > 2


def test_contigs_past_the_cap_are_counted(genome, monkeypatch):
    monkeypatch.setattr(region_module, "MAX_CONTIGS", 1)
    result = genome_region({"genome": "tiny"})
    assert [c.name for c in result.contigs] == ["chr1"] and result.contig_count == 3


def test_a_gene_span_over_the_cap_is_refused(genome, monkeypatch):
    monkeypatch.setattr(sequence_module, "MAX_GENOMIC_BASES", 10)
    message = refused(
        gene_sequence, {"genome": "tiny", "gene": "G1", "kind": "genomic"}
    )
    assert "spans 90 bases; at most 10" in message and "genome_region" in message


def test_transcripts_past_the_cap_are_noted(genome, monkeypatch):
    monkeypatch.setattr(sequence_module, "MAX_TRANSCRIPTS", 1)
    result = gene_sequence({"genome": "tiny", "gene": HELIXER})
    assert len(result.sequences) == 1 and "Showing 1 of 2" in result.notes[0]


def test_a_promoter_over_10_000_bases_is_refused(genome):
    params = {"genome": "tiny", "gene": "G1", "kind": "promoter"}
    assert refused(gene_sequence, dict(params, promoter_length=10_001)).startswith(
        "invalid_input"
    )


def test_more_than_50_genes_are_refused(genome):
    genes = [f"G{i}" for i in range(51)]
    message = refused(gene_annotation, {"genome": "tiny", "genes": genes})
    assert message.startswith("invalid_input")


def test_read_json_pages_keys_with_a_cursor(genome, monkeypatch):
    monkeypatch.setattr(json_files, "MAX_KEYS_PER_PAGE", 2)
    params = {
        "table": "genome_annotation_builds",
        "id": 21,
        "key": ["terms"],
        "list_keys": True,
    }
    first = read_json(params)
    second = read_json(dict(params, cursor=first.next_cursor))
    assert first.keys + second.keys == ["GO:0010345", "GO:0016301", "map00073"]
    assert second.next_cursor is None


def test_read_json_refuses_a_file_over_the_size_cap(genome, monkeypatch):
    monkeypatch.setattr(json_files, "MAX_FILE_BYTES", 10)
    message = refused(read_json, {"table": "genome_annotation_builds", "id": 21})
    assert "too large" in message


def test_list_tables_points_annotation_builds_to_the_tools(genome):
    note = list_tables({}).notes["genome_annotation_builds"]
    assert "gene_annotation" in note and "read_json" in note


# --- which build and version -------------------------------------------------------------


def test_the_newest_ready_browser_build_is_read(genome):
    db, _ = genome
    builds = db.tables["genome_browser_builds"]
    builds.append(dict(builds[0], id=6, build=2, status="building"))
    builds.append(dict(builds[0], id=7, build=3, folder="tiny/v1/browser/b3"))
    version = genome_reads.Version(id=VERSION_ID, name="tiny", version=1)
    assert genome_reads.browser_build(db, version)["id"] == 7


def test_a_bare_name_reads_the_newest_ready_version(genome):
    db, _ = genome
    versions = db.tables["genome_reference_versions"]
    versions.append(dict(versions[0], id=11, version=3))
    assert genome_reads.find_version(db, "TINY").label == "tiny.v3"
    assert genome_reads.find_version(db, "tiny.v1").id == VERSION_ID


def test_the_newest_annotation_build_per_source_is_read(genome):
    db, _ = genome
    rows = db.tables["genome_annotation_builds"]
    rows.append(dict(rows[0], id=22, build=2))
    rows.append(dict(rows[0], id=23, build=3, status="failed"))
    rows.append(dict(rows[0], id=24, source="mercator", build=1))
    version = genome_reads.Version(id=VERSION_ID, name="tiny", version=1)
    picked = genome_reads.annotation_builds(db, version)
    assert [(b["source"], b["id"]) for b in picked] == [
        ("eggnog", 22),
        ("mercator", 24),
    ]


# --- error paths -------------------------------------------------------------------------


def test_a_missing_genome_file_says_it_could_not_be_fetched(genome):
    _, storage = genome
    del storage.files[("genome-references", f"{FOLDER}/genome.fa.gz.gzi")]
    message = refused(genome_region, {"genome": "tiny"})
    assert "couldn't be fetched" in message and "Try again later" in message


def test_an_incomplete_file_record_is_for_the_bloom_team(genome):
    db, _ = genome
    del db.tables["genome_browser_builds"][0]["files"]["gff3_tbi"]
    message = refused(genome_region, {"genome": "tiny"})
    assert "record is incomplete" in message and "the Bloom team" in message


def test_an_unknown_genome_points_to_the_genome_tables(genome):
    message = refused(gene_sequence, {"genome": "nope", "gene": "G1"})
    assert "no genome named 'nope'" in message and "genome_references" in message


# --- the genome version in every answer --------------------------------------------------


def test_read_json_names_the_genome_version(genome):
    result = read_json({"table": "genome_annotation_builds", "id": 21, "key": []})
    assert result.genome == "tiny.v1"


def test_genome_errors_name_the_version(genome, monkeypatch):
    region = {"genome": "tiny", "contig": "chrX", "start": 1, "end": 5}
    assert "'chrX' is not a contig of tiny.v1" in refused(genome_region, region)
    region = {"genome": "tiny", "contig": "chr1", "start": 1, "end": 301}
    assert "chr1 of tiny.v1 is 300 bases long" in refused(genome_region, region)
    monkeypatch.setattr(sequence_module, "MAX_GENOMIC_BASES", 10)
    gene = {"genome": "tiny", "gene": "G1", "kind": "genomic"}
    assert "G1 in tiny.v1 spans 90 bases" in refused(gene_sequence, gene)


def test_a_fetch_problem_names_the_version(genome):
    _, storage = genome
    del storage.files[("genome-references", f"{FOLDER}/genome.fa.gz.gzi")]
    assert "tiny.v1: The genome's files couldn't be fetched" in refused(
        genome_region, {"genome": "tiny"}
    )


# --- small guards ------------------------------------------------------------------------


def test_a_non_ascii_digit_key_is_not_found_not_a_crash(genome):
    key = ["genes", "G1", "terms", "²"]
    message = refused(
        read_json, {"table": "genome_annotation_builds", "id": 21, "key": key}
    )
    assert message.startswith(f"invalid_input: The file has no {key}")


def test_a_file_too_large_once_unzipped_is_refused(genome, monkeypatch):
    monkeypatch.setattr(json_files, "MAX_UNZIPPED_BYTES", 100)
    message = refused(read_json, {"table": "genome_annotation_builds", "id": 21})
    assert "too large once unzipped" in message


def test_gene_matches_past_the_cap_say_so(genome, monkeypatch):
    db, _ = genome
    monkeypatch.setattr(genome_reads, "MAX_GENE_MATCHES", 2)
    genes = db.tables["genome_browser_genes"]
    for gene_id in ("G7", "G8"):
        genes.append(dict(genes[1], gene_id=gene_id, gene_name="MYB41"))
    result = gene_sequence({"genome": "tiny", "gene": "MYB41"})
    assert len(result.matches) == 2 and "at least 2 genes match" in result.notes[0]


def test_a_coding_gene_over_the_span_cap_is_refused(genome, monkeypatch):
    monkeypatch.setattr(sequence_module, "MAX_CODING_SPAN", 10)
    message = refused(gene_sequence, {"genome": "tiny", "gene": "G1"})
    assert "G1 in tiny.v1 spans 90 bases" in message


def test_unknown_bases_are_named():
    from bloom_mcp.data_access import genome_files

    cds = "ATGNNNTAA"
    problems = genome_files.cds_problems(cds, genome_files.translate(cds))
    assert "has 1 codon with an unknown base (X)" in problems
