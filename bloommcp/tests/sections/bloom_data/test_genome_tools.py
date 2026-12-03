"""The genome tools read a real (tiny) browser build through the fake storage and tables."""

from __future__ import annotations

import copy

import pytest
from genome_tools_data import (
    CHR1,
    FOLDER,
    G1_CDS,
    G1_PROTEIN,
    G2_CDS,
    G2_PROTEIN,
    build_files,
    stored,
    tables,
)

from bloom_mcp.contract.errors import BloomMCPError
from bloom_mcp.data_access import genome_cache, json_files
from bloom_mcp.data_access.fake_file_reader import FakeFileReader
from bloom_mcp.data_access.fake_table_reader import FakeTableReader
from bloom_mcp.sections.bloom_data.gene_annotation import gene_annotation
from bloom_mcp.sections.bloom_data.gene_sequence import gene_sequence
from bloom_mcp.sections.bloom_data.genome_region import genome_region
from bloom_mcp.sections.bloom_data.read_json import read_json
from bloom_mcp.tools import _ports


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    return build_files(tmp_path_factory.mktemp("tiny"))


@pytest.fixture
def genome(files, tmp_path, monkeypatch):
    monkeypatch.setenv("BLOOMMCP_GENOME_CACHE", str(tmp_path / "cache"))
    json_files._loaded.clear()
    db = FakeTableReader(copy.deepcopy(tables(files)))
    storage = FakeFileReader(stored(files))
    previous = (_ports.table_reader(), _ports.file_reader())
    _ports.configure(table_reader=db, file_reader=storage)
    yield db, storage
    _ports.configure(table_reader=previous[0], file_reader=previous[1])


def _refused(call, params) -> str:
    with pytest.raises(BloomMCPError) as err:
        call(params)
    return f"{err.value.code}: {err.value.message} {err.value.remedy}"


# --- genome_region ---------------------------------------------------------------------


def test_without_a_contig_lists_contigs_and_names_the_build(genome):
    result = genome_region({"genome": "tiny"})
    assert [(c.name, c.length) for c in result.contigs] == [("chr1", 300), ("chr2", 40)]
    assert result.source.genome == "tiny.v1" and result.source.browser_build == 1


def test_region_sequence_is_one_based_and_inclusive(genome):
    result = genome_region(
        {"genome": "tiny.v1", "contig": "chr1", "start": 11, "end": 19}
    )
    assert result.sequence == CHR1[10:19] == G1_CDS[:9]
    assert {f.type for f in result.features} >= {"gene", "transcript", "CDS"}
    assert result.region == "chr1:11..19"


def test_region_features_only_and_browser_link(genome, monkeypatch):
    monkeypatch.setenv("SITE_URL", "https://bloom.example/")
    result = genome_region(
        {
            "genome": "tiny",
            "contig": "chr1",
            "start": 150,
            "end": 300,
            "with_sequence": False,
        }
    )
    assert result.sequence is None
    assert {f.id for f in result.features if f.type == "gene"} == {"gene:G2"}
    assert result.browser_url == (
        "https://bloom.example/app/jbrowse?genome=tiny.v1&loc=chr1:150..300"
    )


def test_unknown_contig_lists_the_contigs(genome):
    text = _refused(
        genome_region, {"genome": "tiny", "contig": "chr9", "start": 1, "end": 5}
    )
    assert "invalid_input" in text and "chr1, chr2" in text


def test_region_past_the_contig_end_is_refused(genome):
    assert "past it" in _refused(
        genome_region, {"genome": "tiny", "contig": "chr2", "start": 1, "end": 41}
    )


def test_too_long_a_sequence_is_refused_with_the_cap(genome, monkeypatch):
    from bloom_mcp.sections.bloom_data import genome_region as module

    monkeypatch.setattr(module, "MAX_SEQUENCE_BASES", 100)
    text = _refused(
        genome_region, {"genome": "tiny", "contig": "chr1", "start": 1, "end": 200}
    )
    assert "at most 100 bases" in text and "with_sequence" in text


def test_withdrawn_or_unknown_versions_are_refused(genome):
    assert "no ready version" in _refused(genome_region, {"genome": "tiny.v2"})
    assert "no genome named" in _refused(genome_region, {"genome": "nope"})


def test_a_version_without_a_browser_build_says_so(genome):
    db, _ = genome
    db.tables["genome_browser_builds"].clear()
    assert "no genome browser build" in _refused(genome_region, {"genome": "tiny"})


# --- the cache -------------------------------------------------------------------------


def test_files_are_fetched_once_and_checked(genome):
    _, storage = genome
    genome_region({"genome": "tiny"})
    genome_region({"genome": "tiny"})
    downloads = [c for c in storage.calls if c[0] == "download"]
    assert len(downloads) == 5


def test_a_file_that_does_not_match_its_record_is_refused_and_not_kept(genome):
    _, storage = genome
    storage.files[("genome-references", f"{FOLDER}/genes.gff3.gz.tbi")] += b"x"
    assert "genes.gff3.gz.tbi doesn't match" in _refused(
        genome_region, {"genome": "tiny"}
    )
    assert not (genome_cache.build_dir(5) / "verified").exists()


def test_a_slow_fetch_says_try_again(genome, monkeypatch):
    monkeypatch.setattr(genome_cache, "WAIT_SECONDS", 0.0)
    monkeypatch.setattr(
        genome_cache,
        "_fetch",
        lambda build, reader, folder: __import__("time").sleep(0.5),
    )
    assert "Ask again in a minute" in _refused(genome_region, {"genome": "tiny"})


# --- gene_sequence ---------------------------------------------------------------------


def test_protein_and_cds_of_a_plus_strand_gene(genome):
    protein = gene_sequence({"genome": "tiny", "gene": "myb41"})
    assert [(s.id, s.sequence, s.problems) for s in protein.sequences] == [
        ("G1.1", G1_PROTEIN, [])
    ]
    cds = gene_sequence({"genome": "tiny", "gene": "G1", "kind": "cds"})
    assert cds.sequences[0].sequence == G1_CDS


def test_protein_of_a_minus_strand_gene_is_reverse_complemented(genome):
    result = gene_sequence({"genome": "tiny", "gene": "g2.1"})
    assert result.gene.gene_id == "G2"
    assert result.sequences[0].sequence == G2_PROTEIN
    cds = gene_sequence({"genome": "tiny", "gene": "G2", "kind": "cds"})
    assert cds.sequences[0].sequence == G2_CDS


def test_genomic_follows_the_gene_strand(genome):
    plus = gene_sequence({"genome": "tiny", "gene": "G1", "kind": "genomic"})
    assert plus.sequences[0].sequence == CHR1[10:100]
    minus = gene_sequence({"genome": "tiny", "gene": "G2", "kind": "genomic"})
    flipped = CHR1[150:240].translate(str.maketrans("ACGT", "TGCA"))[::-1]
    assert minus.sequences[0].sequence == flipped


def test_promoter_on_the_minus_strand_is_upstream_of_the_gene_end(genome):
    result = gene_sequence(
        {"genome": "tiny", "gene": "G2", "kind": "promoter", "promoter_length": 20}
    )
    assert result.sequences[0].sequence == "GGGGGGGGGGCCCCCTTTTT"
    assert result.notes == []


def test_promoter_clipped_at_the_contig_start_says_so(genome):
    result = gene_sequence(
        {"genome": "tiny", "gene": "G1", "kind": "promoter", "promoter_length": 20}
    )
    assert result.sequences[0].sequence == "C" * 10
    assert "10 of 20" in result.notes[0]


def test_a_gene_with_mixed_strands_gives_only_its_genomic_span(genome):
    result = gene_sequence({"genome": "tiny", "gene": "G3", "kind": "protein"})
    assert result.kind == "genomic" and "disagree on strand" in result.notes[0]


def test_cds_problems_are_named():
    from bloom_mcp.data_access import genome_files

    cds = "ATGTAAGGGC"
    problems = genome_files.cds_problems(cds, genome_files.translate(cds))
    assert any("multiple of 3" in p for p in problems)
    assert any("internal stop" in p for p in problems)


def test_several_matching_genes_are_listed_without_sequence(genome):
    db, _ = genome
    db.tables["genome_browser_genes"].append(
        dict(db.tables["genome_browser_genes"][1], gene_id="G9", gene_name="MYB41")
    )
    result = gene_sequence({"genome": "tiny", "gene": "MYB41"})
    assert [m.gene_id for m in result.matches] == [
        "G1",
        "G9",
    ] and result.sequences == []


def test_an_unknown_gene_is_refused(genome):
    assert "No gene 'XYZ'" in _refused(gene_sequence, {"genome": "tiny", "gene": "XYZ"})


# --- gene_annotation and read_json ------------------------------------------------------


def test_annotation_terms_with_names_grouped_by_kind(genome):
    result = gene_annotation({"genome": "tiny", "genes": ["g1.1", "G2"]})
    [entry] = result.annotations
    assert entry.gene == "g1.1" and entry.name == "MYB41" and entry.source == "eggnog"
    assert entry.terms_by_kind["BP"][0].name == "suberin biosynthetic process"
    assert [t.id for t in entry.terms_by_kind["KEGG"]] == ["map00073"]
    assert result.not_annotated == ["G2"]


def test_no_annotation_build_says_so(genome):
    db, _ = genome
    db.tables["genome_annotation_builds"].clear()
    result = gene_annotation({"genome": "tiny", "genes": ["G1"]})
    assert "no ready annotation build" in result.note and result.not_annotated == ["G1"]


def test_read_json_by_key_with_colons_in_keys(genome):
    result = read_json(
        {"table": "genome_annotation_builds", "id": 21, "key": ["terms", "GO:0010345"]}
    )
    assert result.value == {"kind": "BP", "name": "suberin biosynthetic process"}


def test_read_json_pages_keys(genome):
    first = read_json(
        {
            "table": "genome_annotation_builds",
            "id": 21,
            "key": ["terms"],
            "list_keys": True,
        }
    )
    assert first.keys == ["GO:0010345", "map00073"] and first.next_cursor is None


def test_read_json_describes_a_value_too_large(genome, monkeypatch):
    monkeypatch.setattr(json_files, "MAX_VALUE_CHARS", 10)
    result = read_json(
        {"table": "genome_annotation_builds", "id": 21, "key": ["terms"]}
    )
    assert result.value is None and result.described["first_keys"] == [
        "GO:0010345",
        "map00073",
    ]


def test_read_json_refuses_other_tables_and_missing_keys(genome):
    assert "not 'people'" in _refused(read_json, {"table": "people", "id": 1})
    assert "no ['genes', 'G2']" in _refused(
        read_json,
        {"table": "genome_annotation_builds", "id": 21, "key": ["genes", "G2"]},
    )


def test_read_json_refuses_a_file_that_does_not_match(genome):
    _, storage = genome
    storage.files[("genome-references", "tiny/v1/annotation/eggnog-b1.json.gz")] = b"{}"
    assert "doesn't match" in _refused(
        read_json, {"table": "genome_annotation_builds", "id": 21}
    )
