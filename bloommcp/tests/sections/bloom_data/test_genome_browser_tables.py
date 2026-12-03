"""Claude reads genome browser builds and their gene positions through query_table."""

from __future__ import annotations

import copy
import random

import pytest

from bloom_mcp.contract.errors import BloomMCPError
from bloom_mcp.data_access import table_access
from bloom_mcp.data_access.fake_table_reader import FakeTableReader
from bloom_mcp.sections.bloom_data.list_tables import list_tables
from bloom_mcp.sections.bloom_data.query_table import query_table
from bloom_mcp.tools import _ports

BUILDS = [
    {
        "id": 2,
        "version_id": 7,
        "build": 1,
        "status": "ready",
        "folder": "x/v1/browser/b1",
    },
    {
        "id": 1,
        "version_id": 3,
        "build": 1,
        "status": "ready",
        "folder": "y/v1/browser/b1",
    },
]
# Shuffled, so a test passes only if the tool sorts by the paging key itself.
GENES = [
    {
        "browser_build_id": b,
        "gene_id": f"G{i}",
        "gene_name": f"MYB{i}",
        "contig": "Chr1",
        "gene_start": i * 1000,
        "gene_end": i * 1000 + 500,
        "strand": "+",
    }
    for b in (2, 1)
    for i in (3, 1, 2)
]
random.Random(2).shuffle(GENES)


@pytest.fixture
def genome_db():
    fake = FakeTableReader(
        copy.deepcopy({"genome_browser_builds": BUILDS, "genome_browser_genes": GENES})
    )
    previous = _ports.table_reader()
    _ports.configure(table_reader=fake)
    yield fake
    _ports.configure(table_reader=previous)


def test_both_tables_are_readable():
    for table in ("genome_browser_builds", "genome_browser_genes"):
        assert table_access.is_readable(table)
        assert table not in table_access.EXCLUDED_TABLES


def test_genes_page_by_build_then_gene(genome_db):
    rows = query_table({"table": "genome_browser_genes"}).rows
    assert [(r["browser_build_id"], r["gene_id"]) for r in rows] == [
        (b, f"G{i}") for b in (1, 2) for i in (1, 2, 3)
    ]


def test_a_gene_is_found_by_part_of_its_name(genome_db):
    rows = query_table(
        {
            "table": "genome_browser_genes",
            "filters": [
                {"column": "browser_build_id", "op": "eq", "value": 2},
                {"column": "gene_name", "op": "contains", "value": "yb2"},
            ],
        }
    ).rows
    assert [(r["gene_id"], r["contig"], r["gene_start"]) for r in rows] == [
        ("G2", "Chr1", 2000)
    ]


def test_contains_on_an_unindexed_gene_column_is_refused(genome_db):
    with pytest.raises(BloomMCPError) as err:
        query_table(
            {
                "table": "genome_browser_genes",
                "filters": [{"column": "contig", "op": "contains", "value": "Chr"}],
            }
        )
    assert "gene_id, gene_name" in f"{err.value.message} {err.value.remedy}"


def test_list_tables_gives_sorts_searches_and_the_coordinate_note(genome_db):
    genes = list_tables({"table": "genome_browser_genes"})
    assert genes.sortable == ["browser_build_id", "gene_id"]
    assert genes.contains_columns == ["gene_id", "gene_name"]
    note = list_tables({}).notes["genome_browser_genes"]
    assert "1-based" in note and "genome_browser_builds" in note
    builds = list_tables({"table": "genome_browser_builds"})
    assert builds.sortable == ["folder", "id", "version_id"]
