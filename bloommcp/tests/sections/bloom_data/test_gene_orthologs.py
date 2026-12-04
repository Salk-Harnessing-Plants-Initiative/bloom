"""Orthologs in gene answers, and gene_orthologs placing them across Bloom's genomes."""

from __future__ import annotations

import time

import pytest
from gene_orthologs_data import (
    ARABIDOPSIS,
    MAIZE,
    OG1_BY_SPECIES,
    STRAY,
    TINY2_GFF3,
    add_orthologs,
)
from genome_tools_data import HELIXER, build_files, refused

from bloom_mcp.data_access import genome_cache, genome_orthologs
from bloom_mcp.data_access.table_ports import DatabaseBusy
from bloom_mcp.sections.bloom_data import gene_orthologs as orthologs_module
from bloom_mcp.sections.bloom_data.gene_annotation import gene_annotation
from bloom_mcp.sections.bloom_data.gene_orthologs import gene_orthologs
from bloom_mcp.sections.bloom_data.gene_sequence import gene_sequence
from bloom_mcp.sections.bloom_data.genome_region import genome_region


@pytest.fixture(scope="module")
def tiny2_files(tmp_path_factory):
    return build_files(tmp_path_factory.mktemp("tiny2"), TINY2_GFF3)


@pytest.fixture
def two_genomes(genome, tiny2_files):
    db, storage = genome
    add_orthologs(db, storage, tiny2_files)
    return db, storage


# --- orthologs named in gene answers -----------------------------------------------------


def test_a_gene_answer_names_its_orthogroup_by_species(two_genomes):
    result = gene_sequence({"genome": "tiny", "gene": "G1"})
    assert result.orthologs.ortho_group == "OG1"
    assert result.orthologs.genes == 6 and result.orthologs.by_species == OG1_BY_SPECIES
    assert "gene_orthologs" in result.orthologs.note


def test_a_gene_without_an_orthogroup_says_so(two_genomes):
    result = gene_sequence({"genome": "tiny", "gene": "P1"})
    assert result.orthologs.ortho_group is None
    assert result.orthologs.note == "No orthogroup is recorded in Bloom for P1."


def test_an_arabidopsis_gene_finds_its_annotated_id(two_genomes):
    result = gene_sequence({"genome": "tiny2", "gene": "AT4G28110"})
    assert result.orthologs.ortho_group == "OG1"


def test_gene_annotation_names_each_gene_s_orthogroup_in_few_reads(two_genomes):
    db, _ = two_genomes
    before = len(db.calls)
    result = gene_annotation(
        {"genome": "tiny", "genes": ["G1", f"{HELIXER}.t1", "P1", "NOPE"]}
    )
    groups = {gene: o.ortho_group for gene, o in result.orthologs.items()}
    assert groups == {"G1": "OG1", HELIXER: "OG2", "P1": None}
    genes_reads = [c for c in db.calls[before:] if c == "genes"]
    assert len(genes_reads) <= 2


# --- gene_orthologs ------------------------------------------------------------------------


def test_orthologs_are_placed_in_each_genome_with_protein_identity(two_genomes):
    result = gene_orthologs({"genome": "tiny", "gene": "MYB41"})
    assert result.query.gene_id == "G1" and result.query.genome == "tiny.v1"
    assert result.ortho_group == "OG1" and result.genes == 6
    placed = [(p.genome, p.gene_id) for p in result.placed]
    assert placed == [("tiny.v1", "G2"), ("tiny2.v1", "AT4G28110"), ("tiny2.v1", "Q1")]
    q1 = result.placed[2]
    assert q1.identity == 1.0 and q1.protein_length == 5
    assert q1.query_coverage == 1.0 and q1.target_coverage == 1.0
    assert q1.contig == "chr1" and q1.start == 11 and q1.end == 100
    assert 0 < result.placed[0].identity < 1


def test_members_in_no_loaded_genome_are_listed_by_species(two_genomes):
    result = gene_orthologs({"genome": "tiny", "gene": "G1"})
    assert result.not_placed == {
        "Zea mays": [MAIZE],
        "species not recorded": [STRAY],
    }


def test_an_annotated_arabidopsis_id_is_placed_by_its_plain_id(two_genomes):
    result = gene_orthologs({"genome": "tiny", "gene": "G1"})
    arabidopsis = [p for p in result.placed if p.gene_id == "AT4G28110"]
    assert arabidopsis[0].listed_as == ARABIDOPSIS


def test_genomes_limits_where_orthologs_are_placed(two_genomes):
    result = gene_orthologs({"genome": "tiny", "gene": "G1", "genomes": ["tiny2"]})
    assert {p.genome for p in result.placed} == {"tiny2.v1"}
    assert result.in_other_genomes == {"tiny.v1": ["G2"]}
    assert "G2" not in sum(result.not_placed.values(), [])


def test_a_named_genome_without_a_build_is_noted(two_genomes):
    db, _ = two_genomes
    db.tables["genome_reference_versions"].append(
        {"id": 20, "genome_id": 4, "version": 2, "status": "ready"}
    )
    result = gene_orthologs(
        {"genome": "tiny", "gene": "G1", "genomes": ["tiny2.v2", "tiny"]}
    )
    assert result.genomes_searched == ["tiny.v1"]
    assert any("tiny2.v2 has no genome browser build" in n for n in result.notes)


def test_an_empty_genomes_list_is_refused(two_genomes):
    assert refused(gene_orthologs, {"genome": "tiny", "gene": "G1", "genomes": []})


def test_an_uncached_genome_is_placed_without_identity(two_genomes, monkeypatch):
    genome_region({"genome": "tiny"})
    monkeypatch.setattr(orthologs_module, "OTHER_GENOMES_WAIT_SECONDS", 0.0)
    monkeypatch.setattr(
        genome_cache, "_fetch", lambda build, reader, folder: time.sleep(0.5)
    )
    result = gene_orthologs({"genome": "tiny", "gene": "G1"})
    tiny2 = [p for p in result.placed if p.genome == "tiny2.v1"]
    assert tiny2 and all(p.identity is None for p in tiny2)
    assert any("tiny2.v1 is being prepared" in n for n in result.notes)


def test_only_the_first_members_are_aligned(two_genomes, monkeypatch):
    monkeypatch.setattr(orthologs_module, "MAX_ALIGNED", 1)
    result = gene_orthologs({"genome": "tiny", "gene": "G1"})
    assert [p.identity is not None for p in result.placed] == [True, False, False]
    assert any("1 of 3 placed genes were aligned" in n for n in result.notes)


def test_a_gene_without_an_orthogroup_has_no_orthologs(two_genomes):
    result = gene_orthologs({"genome": "tiny", "gene": "P1"})
    assert result.ortho_group is None and result.placed == []
    assert "No orthogroup is recorded in Bloom for P1" in result.notes[0]


def test_an_unknown_gene_is_refused(two_genomes):
    assert "No gene 'NOPE' in tiny.v1" in refused(
        gene_orthologs, {"genome": "tiny", "gene": "NOPE"}
    )


def test_list_tables_points_genes_to_gene_orthologs(two_genomes):
    from bloom_mcp.sections.bloom_data.list_tables import list_tables

    assert "gene_orthologs" in list_tables({}).notes["genes"]


def test_alignment_work_is_capped_per_call(two_genomes, monkeypatch):
    monkeypatch.setattr(orthologs_module, "MAX_ALIGN_CELLS", 30)
    result = gene_orthologs({"genome": "tiny", "gene": "G1"})
    assert [p.identity is not None for p in result.placed] == [True, False, False]
    assert any("alignment work reached its limit" in n for n in result.notes)


# --- ortholog reads ------------------------------------------------------------------------


def test_a_gene_answer_survives_failed_ortholog_reads(two_genomes, monkeypatch):
    def busy(reader, gene_ids):
        raise DatabaseBusy("busy")

    monkeypatch.setattr(genome_orthologs, "genes_rows", busy)
    result = gene_sequence({"genome": "tiny", "gene": "G1", "kind": "protein"})
    assert result.sequences and result.orthologs is None
    assert any("couldn't read orthogroups" in n for n in result.notes)
    annotated = gene_annotation({"genome": "tiny", "genes": ["G1"]})
    assert annotated.orthologs == {}
    assert any("couldn't read orthogroups" in n for n in annotated.notes)


def test_arabidopsis_ids_are_found_in_one_read(two_genomes):
    db, _ = two_genomes
    db.tables["genes"] += [
        {
            "gene_id": f"AT1G0{n}010.Araport11.447",
            "ortho_group": None,
            "reference_id": 4,
        }
        for n in range(1, 4)
    ]
    asked = ["AT4G28110", "AT1G01010", "at1g02010", "AT1G03010", "AT5G99999"]
    before = len(db.calls)
    found = genome_orthologs.genes_rows(db, asked)
    assert [c for c in db.calls[before:] if c == "genes"] == ["genes", "genes"]
    assert found["AT4G28110"]["gene_id"] == ARABIDOPSIS
    assert found["at1g02010"]["gene_id"] == "AT1G02010.Araport11.447"
    assert "AT5G99999" not in found


@pytest.mark.parametrize("bulk", [True, False])
def test_a_large_orthogroup_is_cut_the_same_way_either_read(two_genomes, bulk):
    db, _ = two_genomes
    db.tables["genes"] += [
        {"gene_id": f"BIG{n:04d}", "ortho_group": "OGBIG", "reference_id": 1}
        for n in range(250)
    ]
    if not bulk:
        db.tables["genes"] += [
            {"gene_id": f"PAD{n:04d}", "ortho_group": "OGPAD", "reference_id": 1}
            for n in range(900)
        ]
    names = ["OGBIG"] if bulk else ["OGBIG", "OGPAD"]
    group = genome_orthologs.orthogroups(db, names)["OGBIG"]
    assert len(group.members) == genome_orthologs.MAX_MEMBERS and not group.complete
    assert group.members[0]["gene_id"] == "BIG0000"


def test_protein_identity_has_known_values():
    found = genome_orthologs.protein_identity("MKPGF*", "MAWA*")
    assert found == genome_orthologs.Identity(0.25, 0.8, 1.0)
    assert genome_orthologs.protein_identity("MK", "MK") == genome_orthologs.Identity(
        1.0, 1.0, 1.0
    )


@pytest.mark.parametrize(("query", "target"), [("*", "MK"), ("MK", "*"), ("", "")])
def test_an_empty_protein_has_no_identity(query, target):
    assert genome_orthologs.protein_identity(query, target) is None
