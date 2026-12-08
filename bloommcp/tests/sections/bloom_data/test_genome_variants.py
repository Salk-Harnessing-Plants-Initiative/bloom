"""genome_variants reads a real (tiny) two-piece variant set through the fake storage and
tables, fetching only the pieces that hold the asked contig."""

from __future__ import annotations

import pytest
from genome_tools_data import refused
from genome_variants_data import SET_FOLDER, add_to, build_pieces, variant_set

from bloom_mcp.sections.bloom_data import genome_variants as module
from bloom_mcp.sections.bloom_data.genome_variants import filters_note, genome_variants


@pytest.fixture(scope="module")
def pieces(tmp_path_factory):
    return build_pieces(tmp_path_factory.mktemp("variants"))


@pytest.fixture
def variants(genome, pieces):
    db, storage = genome
    add_to(db, storage, pieces)
    return db, storage


def _downloaded(storage) -> list[str]:
    return [c[2].rsplit("/", 1)[-1] for c in storage.calls if c[0] == "download"]


def test_variants_in_a_gene_with_flanks_name_the_set_and_its_filters(variants):
    result = genome_variants({"genome": "tiny", "gene": "MYB41", "flank": 10})
    assert result.gene == "G1" and result.region == "chr1:1..110"
    assert [v.position for v in result.variants] == [5, 15]
    first, second = result.variants
    assert (first.ref, first.alts, first.id) == ("C", ["T"], "rs1")
    assert first.allele_counts == [3, 3] and first.missing_alleles == 2
    assert first.alt_frequencies == [0.5]
    assert second.alts == ["G", "T"] and second.allele_counts == [4, 3, 1]
    assert first.genotypes is None
    named = result.variant_set
    assert (named.name, named.citation, named.doi) == (
        "Tiny panel",
        "Doe et al. 2026",
        "10.1234/tiny",
    )
    assert "below 0.05" in result.filters_note and "20%" in result.filters_note


def test_genotypes_by_accession_and_sample_name(variants):
    result = genome_variants(
        {
            "genome": "tiny.v1",
            "contig": "chr1",
            "start": 1,
            "end": 20,
            "samples": ["col-0", "S3", "nope"],
        }
    )
    assert [(s.sample, s.accession) for s in result.samples] == [
        ("S1", "Col-0"),
        ("S2", "Col-0"),
        ("S3", "Ler-0"),
    ]
    assert result.unmatched_samples == ["nope"]
    assert result.variants[0].genotypes == {"S1": "0/0", "S2": "0/1", "S3": "1/1"}
    assert result.variants[1].genotypes["S3"] == "1|1"


def test_only_the_piece_holding_the_contig_is_fetched_once(variants):
    _, storage = variants
    genome_variants({"genome": "tiny", "contig": "chr3", "start": 1, "end": 220})
    result = genome_variants(
        {"genome": "tiny", "contig": "chr3", "start": 1, "end": 220}
    )
    assert [v.position for v in result.variants] == [50]
    assert _downloaded(storage) == ["variants.0002.vcf.gz", "variants.0002.vcf.gz.csi"]


def test_no_ready_variant_set_says_so(genome):
    db, _ = genome
    db.tables["genome_variant_sets"] = []
    text = refused(genome_variants, {"genome": "tiny", "gene": "MYB41"})
    assert "tiny.v1 has no variant set" in text


def test_a_withdrawn_set_is_not_read(variants, pieces):
    db, _ = variants
    db.tables["genome_variant_sets"] = [variant_set(pieces, status="withdrawn")]
    assert "no variant set" in refused(
        genome_variants, {"genome": "tiny", "gene": "G1"}
    )


def test_a_contig_without_variants_lists_the_set_s_contigs(variants):
    text = refused(
        genome_variants, {"genome": "tiny", "contig": "chr2", "start": 1, "end": 9}
    )
    assert "invalid_input" in text and "chr1, chr3" in text


def test_more_variants_than_the_cap_are_counted_not_cut(variants, monkeypatch):
    monkeypatch.setattr(module, "MAX_VARIANTS", 2)
    result = genome_variants(
        {"genome": "tiny", "contig": "chr1", "start": 1, "end": 300}
    )
    assert len(result.variants) == 2 and result.variants_total == 4
    assert any("first 2 of 4" in n for n in result.notes)


def test_too_long_a_region_is_refused_with_the_cap(variants, monkeypatch):
    monkeypatch.setattr(module, "MAX_SPAN", 100)
    text = refused(
        genome_variants, {"genome": "tiny", "contig": "chr1", "start": 1, "end": 101}
    )
    assert "at most 100 bases" in text


def test_a_piece_that_does_not_match_its_record_is_refused(variants):
    _, storage = variants
    storage.files[("genome-references", f"{SET_FOLDER}/variants.0001.vcf.gz")] += b"x"
    text = refused(
        genome_variants, {"genome": "tiny", "contig": "chr1", "start": 1, "end": 9}
    )
    assert "variants.0001.vcf.gz doesn't match" in text and "Bloom team" in text


def test_a_set_is_picked_by_name_and_the_others_are_listed(variants, pieces):
    db, storage = variants
    db.tables["genome_variant_sets"].append(
        variant_set(
            pieces, id=41, set_number=2, name="Newer", folder="tiny/v1/variants/s2"
        )
    )
    for name, data in pieces.items():
        storage.files[("genome-references", f"tiny/v1/variants/s2/{name}")] = data
    newest = genome_variants({"genome": "tiny", "gene": "G1"})
    assert newest.variant_set.name == "Newer" and newest.other_sets == ["Tiny panel"]
    asked = genome_variants(
        {"genome": "tiny", "gene": "G1", "variant_set": "tiny PANEL"}
    )
    assert asked.variant_set.id == 40
    text = refused(
        genome_variants, {"genome": "tiny", "gene": "G1", "variant_set": "no"}
    )
    assert "Newer, Tiny panel" in text


@pytest.mark.parametrize(
    "params",
    [
        {"gene": "G1", "contig": "chr1"},
        {"contig": "chr1", "start": 1},
        {"contig": "chr1", "start": 9, "end": 1},
    ],
)
def test_a_gene_or_a_whole_region_is_needed(variants, params):
    assert "invalid_input" in refused(genome_variants, {"genome": "tiny", **params})


def test_an_unknown_gene_is_refused(variants):
    assert "No gene 'XYZ'" in refused(
        genome_variants, {"genome": "tiny", "gene": "XYZ"}
    )


def test_filters_note_names_an_unfiltered_set():
    note = filters_note(
        {"genotypes": "GT only", "pass_only": False, "min_maf": 0.0, "max_missing": 1.0}
    )
    assert note == "Genotypes only. Every site in the VCF was kept."
