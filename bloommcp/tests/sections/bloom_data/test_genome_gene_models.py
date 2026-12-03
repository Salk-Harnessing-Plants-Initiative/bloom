"""Transcript ids, CDS phase, stop_codon lines and trans-spliced transcripts in the genome
tools, on the tiny genome's chr3."""

from __future__ import annotations

from genome_tools_data import (
    H1_T1_PROTEIN,
    H1_T2_PROTEIN,
    HELIXER,
    P1_PROTEIN,
    S1_PROTEIN,
)

from bloom_mcp.sections.bloom_data.gene_annotation import gene_annotation
from bloom_mcp.sections.bloom_data.gene_sequence import gene_sequence

# --- transcript ids --------------------------------------------------------------------


def test_a_gene_id_gives_every_transcript(genome):
    result = gene_sequence({"genome": "tiny", "gene": HELIXER})
    assert [(s.id, s.sequence) for s in result.sequences] == [
        (f"{HELIXER}.t1", H1_T1_PROTEIN),
        (f"{HELIXER}.t2", H1_T2_PROTEIN),
    ]
    assert result.asked == HELIXER and result.transcript is None


def test_a_transcript_id_gives_its_gene_and_only_that_transcript(genome):
    result = gene_sequence({"genome": "tiny", "gene": f"{HELIXER}.t2"})
    assert result.gene.gene_id == HELIXER and result.transcript == f"{HELIXER}.t2"
    assert [(s.id, s.sequence) for s in result.sequences] == [
        (f"{HELIXER}.t2", H1_T2_PROTEIN)
    ]
    assert result.notes[0] == (
        f"{HELIXER}.t2 is transcript 2 of gene {HELIXER} in tiny.v1. Only that "
        "transcript is shown."
    )


def test_a_transcript_id_for_the_gene_span_says_it_is_the_gene_s(genome):
    result = gene_sequence(
        {"genome": "tiny", "gene": f"{HELIXER}.t1", "kind": "genomic"}
    )
    assert result.sequences[0].id == HELIXER
    assert "transcript 1 of gene" in result.notes[0] and "gene's" in result.notes[0]


def test_a_gene_whose_own_id_ends_like_a_transcript_is_not_trimmed(genome):
    db, _ = genome
    genes = db.tables["genome_browser_genes"]
    genes.append(dict(genes[3], gene_id=f"{HELIXER}.t1"))
    result = gene_sequence({"genome": "tiny", "gene": f"{HELIXER}.t1"})
    assert result.gene.gene_id == f"{HELIXER}.t1" and result.transcript is None


def test_annotation_of_a_transcript_names_its_gene(genome):
    result = gene_annotation({"genome": "tiny", "genes": [f"{HELIXER}.t1"]})
    [entry] = result.annotations
    assert entry.asked == f"{HELIXER}.t1" and entry.gene == HELIXER
    assert entry.terms_by_kind["MF"][0].name == "kinase activity"
    assert result.notes[0] == (
        f"{HELIXER}.t1 was read as a transcript of gene {HELIXER} in tiny.v1; terms "
        "are recorded per gene."
    )


def test_annotation_by_gene_name_finds_the_gene(genome):
    result = gene_annotation({"genome": "tiny", "genes": ["myb41"]})
    [entry] = result.annotations
    assert entry.asked == "myb41" and entry.gene == "G1"
    assert result.notes[0] == "myb41 is gene G1 in tiny.v1 (by name)."


def test_annotation_splits_genes_without_terms_from_genes_not_in_the_genome(genome):
    result = gene_annotation({"genome": "tiny", "genes": ["G1", "G2", "P1.1", "NOPE"]})
    assert [a.gene for a in result.annotations] == ["G1"]
    assert result.no_terms == ["G2", "P1.1"]
    assert result.not_in_genome == ["NOPE"]


def test_annotation_without_a_browser_build_cannot_tell_the_two_apart(genome):
    db, _ = genome
    db.tables["genome_browser_builds"].clear()
    result = gene_annotation({"genome": "tiny", "genes": ["G2", "NOPE"]})
    assert result.no_terms == ["G2", "NOPE"] and result.not_in_genome == []
    assert any("no genome browser build" in n for n in result.notes)


# --- CDS phase, stop_codon lines, trans-splicing -----------------------------------------


def test_a_phase_1_cds_skips_its_first_base(genome):
    result = gene_sequence({"genome": "tiny", "gene": "P1"})
    [protein] = result.sequences
    assert protein.sequence == P1_PROTEIN and protein.phase == 1
    assert any("phase 1" in p for p in protein.problems)
    [cds] = gene_sequence({"genome": "tiny", "gene": "P1", "kind": "cds"}).sequences
    assert cds.sequence == "CGCATGGTAA" and cds.phase == 1


def test_a_minus_strand_phase_reads_from_the_highest_cds_part(genome):
    result = gene_sequence({"genome": "tiny", "gene": "P2"})
    assert result.sequences[0].sequence == P1_PROTEIN
    assert result.sequences[0].phase == 2
    assert any("phase 2" in p for p in result.sequences[0].problems)


def test_a_stop_codon_line_outside_the_cds_is_added(genome):
    result = gene_sequence({"genome": "tiny", "gene": "S1"})
    assert result.sequences[0].sequence == S1_PROTEIN
    assert result.sequences[0].problems == []


def test_a_stop_codon_line_inside_the_cds_is_not_added_twice(genome):
    result = gene_sequence({"genome": "tiny", "gene": f"{HELIXER}.t1", "kind": "cds"})
    assert result.sequences[0].sequence == "ATGCCCAAAGGGTTTTAG"


def test_a_trans_spliced_transcript_is_not_joined(genome):
    result = gene_sequence({"genome": "tiny", "gene": "T1"})
    assert result.sequences == []
    assert "T1.1" in result.notes[0] and "strand" in result.notes[0]


def test_a_transcript_the_gene_does_not_have_is_named_not_invented(genome):
    for kind in ("protein", "genomic"):
        result = gene_sequence({"genome": "tiny", "gene": "G1.7", "kind": kind})
        assert result.sequences == [] and result.transcript is None
        assert result.notes == [
            "G1 has no transcript G1.7 in tiny.v1; its transcripts are G1.1."
        ]


def test_annotation_does_not_claim_a_transcript_exists(genome):
    result = gene_annotation({"genome": "tiny", "genes": ["G1.7"]})
    assert [a.gene for a in result.annotations] == ["G1"]
    assert "G1.7 was read as a transcript of gene G1 in tiny.v1" in result.notes[0]
