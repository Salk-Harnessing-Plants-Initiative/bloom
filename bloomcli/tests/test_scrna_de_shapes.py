"""`bloomctl scrna de load`'s three shapes of result: each cell type against the rest, each
cell type against one cell type (scanpy's reference = a cluster), and two genotypes within each
cell type (one column per cell type, as MYB41's de_genotype_* blocks are), read into comparisons
and written as one DE run."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scrna_fake_db import FakeClient

from bloomctl.scrna import _de, _de_shapes
from bloomctl.scrna._writer import LoadError, Marker, Writer

GENES = ["G1", "G2", "G3"]
# Cell types A (3 cells), B (2) and C (1); genotypes WT and mut.
CELLS = {"n_cells": 6, "labels": ["A", "A", "A", "B", "B", "C"],
         "genotypes": ["WT", "mut", "mut", "WT", "mut", "WT"],
         "x": [0.0, 1.0, 2.0, 5.0, 6.0, 9.0], "y": [0.0, 1.0, 2.0, 5.0, 6.0, 9.0]}


def _records(values: dict[str, list], dtype) -> np.ndarray:
    groups = list(values)
    return np.rec.fromarrays([np.asarray(values[g], dtype=dtype) for g in groups], names=groups)


def _genotype_block(**params) -> dict:
    """mut vs WT within each cell type: each column in its own gene order, prose params, and C
    not tested (too few cells), as MYB41's blocks are."""
    return {
        "params": {"groupby": "leiden", "group": "mut nuclei of the same cluster",
                   "reference": "WT nuclei of the same cluster",
                   "method": "negative binomial GLM, Wald test", **params},
        "names": _records({"A": ["G1", "G2", "G3"], "B": ["G3", "G1", "G2"],
                           "C": ["G1", "G2", "G3"]}, object),
        "logfoldchanges": _records({"A": [2.0, -1.0, 0.5], "B": [4.0, 1.5, -3.0],
                                    "C": [np.nan] * 3}, float),
        "pvals": _records({"A": [1e-6, 0.01, 0.4], "B": [1e-3, 0.2, 0.05],
                           "C": [np.nan] * 3}, float),
        "pvals_adj": _records({"A": [1e-5, 0.02, 0.5], "B": [1e-2, 0.3, 0.1],
                               "C": [np.nan] * 3}, float),
        "pts": pd.DataFrame({"A": [0.9, 0.5, 0.1], "B": [0.2, 0.6, 0.8], "C": [0.0] * 3},
                            index=GENES),
        "pts_rest": pd.DataFrame({"A": [0.3, 0.4, 0.2], "B": [0.1, 0.5, 0.7], "C": [0.0] * 3},
                                 index=GENES),
    }


def _cluster_block(reference: str, groups=("A", "B")) -> dict:
    """scanpy's rank_genes_groups with reference = one cluster: a column per tested group."""
    column = {g: ["G1", "G2", "G3"] for g in groups}
    return {
        "params": {"groupby": "leiden", "reference": reference, "method": "wilcoxon"},
        "names": _records(column, object),
        "logfoldchanges": _records({g: [1.0, 0.5, -0.5] for g in groups}, float),
        "pvals": _records({g: [1e-4, 0.1, 0.5] for g in groups}, float),
        "pvals_adj": _records({g: [1e-3, 0.2, 0.6] for g in groups}, float),
    }


def _read(stored, genotypes=None):
    return _de_shapes.from_block(stored, "de_x", "leiden", CELLS, genotypes)


def _rows(result):
    return [(c.cluster, c.group1, c.group2, c.kind, c.contrast, c.n_group1, c.n_group2)
            for c in result.comparisons]


# --- genotype within each cell type --------------------------------------------


def test_genotypes_within_each_cell_type_with_their_cell_counts():
    result = _read(_genotype_block(), ("mut", "WT"))
    assert _rows(result) == [
        ("A", "mut", "WT", "genotype", "mut_vs_WT", 2, 1),
        ("B", "mut", "WT", "genotype", "mut_vs_WT", 1, 1),
        ("C", "mut", "WT", "genotype", "mut_vs_WT", 0, 1),
    ]
    assert not result.one_vs_rest


def test_each_cell_types_genes_are_read_in_its_own_columns_order():
    b = _read(_genotype_block(), ("mut", "WT")).comparisons[1]
    by_gene = {g["gene"]: g for g in b.genes}
    assert (by_gene["G3"]["log2fc"], by_gene["G3"]["pvalue"]) == (4.0, 1e-3)
    assert (by_gene["G2"]["log2fc"], by_gene["G2"]["fdr"]) == (-3.0, 0.1)


def test_shares_come_from_the_first_and_second_genotype():
    a = _read(_genotype_block(), ("mut", "WT")).comparisons[0]
    g1 = next(g for g in a.genes if g["gene"] == "G1")
    assert (g1["pct_1"], g1["pct_2"]) == (0.9, 0.3)


def test_a_cell_type_with_no_results_has_no_genes():
    c = _read(_genotype_block(), ("mut", "WT")).comparisons[2]
    assert c.genes == []


def test_the_run_is_named_for_its_method_and_fingerprinted_with_its_genotypes():
    result = _read(_genotype_block(), ("mut", "WT"))
    assert result.method == "negative binomial GLM, Wald test-within-cluster"
    assert result.params_hash == _read(_genotype_block(), ("mut", "WT")).params_hash
    assert result.params_hash != _de.fingerprint(result.method, result.params)


def test_a_block_under_another_key_is_another_run():
    genotype = _de_shapes.from_block(_genotype_block(), "de_y", "leiden", CELLS, ("mut", "WT"))
    assert genotype.params_hash != _read(_genotype_block(), ("mut", "WT")).params_hash
    vs_cluster = _de_shapes.from_block(_cluster_block("C"), "de_y", "leiden", CELLS)
    assert vs_cluster.params_hash != _read(_cluster_block("C")).params_hash


def test_genotypes_in_the_wrong_order_are_refused_with_the_right_one():
    with pytest.raises(LoadError, match="other way round: --genotypes mut WT"):
        _read(_genotype_block(), ("WT", "mut"))


def test_genotypes_the_block_doesnt_compare_are_refused():
    cells = {**CELLS, "genotypes": ["WT", "mut", "oe", "WT", "oe", "WT"]}
    with pytest.raises(LoadError, match="'mut nuclei.*'WT nuclei.*not 'oe' with 'WT'"):
        _de_shapes.from_block(_genotype_block(), "de_x", "leiden", cells, ("oe", "WT"))


def test_a_genotype_is_matched_as_a_whole_word():
    cells = {**CELLS, "genotypes": ["WT", "mut", "mut2", "WT", "mut2", "WT"]}
    with pytest.raises(LoadError, match="not 'mut2' with 'WT'"):
        _de_shapes.from_block(_genotype_block(), "de_x", "leiden", cells, ("mut2", "WT"))
    hyphen = _genotype_block(group="Col-0 nuclei", reference="pFACT nuclei")
    cells = {**CELLS, "genotypes": ["Col-0", "pFACT", "Col", "Col-0", "pFACT", "Col-0"]}
    with pytest.raises(LoadError, match="not 'Col' with 'pFACT'"):
        _de_shapes.from_block(hyphen, "de_x", "leiden", cells, ("Col", "pFACT"))
    result = _de_shapes.from_block(hyphen, "de_x", "leiden", cells, ("Col-0", "pFACT"))
    assert result.comparisons[0].contrast == "Col-0_vs_pFACT"


# A dataset with a single and a double mutant: "myb41" is a whole word inside "myb41 myb53".
NESTED = {**CELLS, "genotypes": ["WT", "myb41", "myb41 myb53", "WT", "myb41 myb53", "myb41"]}


def _nested(group, reference, genotypes):
    block = _genotype_block(group=group, reference=reference)
    return _de_shapes.from_block(block, "de_x", "leiden", NESTED, genotypes)


def test_a_genotype_inside_a_longer_recorded_genotype_is_not_its_group():
    with pytest.raises(LoadError, match="not 'myb41' with 'WT'"):
        _nested("myb41 myb53 nuclei", "WT nuclei", ("myb41", "WT"))
    result = _nested("myb41 myb53 nuclei", "WT nuclei", ("myb41 myb53", "WT"))
    assert result.comparisons[0].contrast == "myb41 myb53_vs_WT"


def test_the_shorter_genotype_still_loads_its_own_block():
    result = _nested("myb41 nuclei", "WT nuclei", ("myb41", "WT"))
    assert result.comparisons[0].contrast == "myb41_vs_WT"


def test_a_genotype_inside_a_longer_one_is_not_the_reference_either():
    with pytest.raises(LoadError, match="not 'WT' with 'myb41'"):
        _nested("WT nuclei", "myb41 myb53 nuclei", ("WT", "myb41"))


def test_dot_and_colon_edges_follow_the_longest_genotype_too():
    cells = {**CELLS, "genotypes": ["WT", "MYB41", "35S:MYB41", "WT", "MYB41.1", "MYB41"]}
    for group in ("35S:MYB41 nuclei", "MYB41.1 nuclei"):
        block = _genotype_block(group=group, reference="WT nuclei")
        with pytest.raises(LoadError, match="not 'MYB41' with 'WT'"):
            _de_shapes.from_block(block, "de_x", "leiden", cells, ("MYB41", "WT"))


def test_a_swap_is_still_named_with_nested_genotypes():
    with pytest.raises(LoadError, match="other way round: --genotypes myb41 myb53 WT"):
        _nested("myb41 myb53 nuclei", "WT nuclei", ("WT", "myb41 myb53"))


def test_a_phrase_naming_two_unrelated_genotypes_is_refused_both_ways():
    cells = {**CELLS, "genotypes": ["Col-0", "pFACT", "pFACT", "Col-0", "pFACT", "Col-0"]}
    block = _genotype_block(group="pFACT (vs Col-0)", reference="Col-0 (vs pFACT)")
    for order in (("pFACT", "Col-0"), ("Col-0", "pFACT")):
        with pytest.raises(LoadError):
            _de_shapes.from_block(block, "de_x", "leiden", cells, order)


def test_a_group_naming_two_genotypes_is_refused_even_when_the_reference_is_clear():
    cells = {**CELLS, "genotypes": ["Col-0", "pFACT", "pHORST", "Col-0", "pFACT", "pHORST"]}
    block = _genotype_block(group="pFACT and pHORST nuclei", reference="Col-0 nuclei")
    with pytest.raises(LoadError, match=r"group .*names more than one genotype \(pFACT, pHORST\)"):
        _de_shapes.from_block(block, "de_x", "leiden", cells, ("pFACT", "Col-0"))


def test_a_block_that_doesnt_describe_its_group_is_refused():
    stored = _genotype_block()
    del stored["params"]["group"]
    with pytest.raises(LoadError, match="no params group"):
        _read(stored, ("mut", "WT"))


def test_a_dataset_without_genotypes_is_refused():
    cells = {**CELLS, "genotypes": None}
    with pytest.raises(LoadError, match="records no genotypes"):
        _de_shapes.from_block(_genotype_block(), "de_x", "leiden", cells, ("mut", "WT"))


def test_a_genotype_with_no_cells_is_refused():
    with pytest.raises(LoadError, match="'oe'.*WT, mut"):
        _read(_genotype_block(), ("oe", "WT"))


def test_the_same_genotype_twice_is_refused():
    with pytest.raises(LoadError, match="two different genotypes"):
        _read(_genotype_block(), ("WT", "WT"))


# --- one cell type against another ---------------------------------------------


def test_each_cell_type_against_one_cell_type_is_stored_under_the_tested_one():
    result = _read(_cluster_block("C"))
    assert _rows(result) == [
        ("A", "A", "C", "cluster", "A_vs_C", 3, 1),
        ("B", "B", "C", "cluster", "B_vs_C", 2, 1),
    ]
    assert result.method == "scanpy-wilcoxon-vs-cluster"
    assert not result.one_vs_rest


def test_against_a_cluster_pct_2_is_that_clusters_share():
    stored = _cluster_block("C")
    stored["pts"] = pd.DataFrame({"A": [0.9, 0.5, 0.1], "B": [0.8, 0.4, 0.2],
                                  "C": [0.3, 0.2, 0.7]}, index=GENES)
    a = _read(stored).comparisons[0]
    assert [(g["gene"], g["pct_1"], g["pct_2"]) for g in a.genes] == [
        ("G1", 0.9, 0.3), ("G2", 0.5, 0.2), ("G3", 0.1, 0.7)]


def test_the_reference_gets_no_comparison_of_its_own():
    result = _read(_cluster_block("A", groups=("A", "B", "C")))
    assert [c.cluster for c in result.comparisons] == ["B", "C"]


# --- each cell type against the rest --------------------------------------------


def test_a_one_vs_rest_block_reads_as_the_upload_reads_it():
    result = _read(_cluster_block("rest", groups=("A", "B", "C")))
    assert _rows(result)[0] == ("A", "A", "rest", "cluster", "A_vs_rest", 3, 3)
    assert result.one_vs_rest
    assert result.params_hash == _de._result(
        _cluster_block("rest", groups=("A", "B", "C")), "de_x", "leiden", CELLS).params_hash


# --- what the block and the options must agree on ---------------------------------


def test_a_genotype_block_without_genotypes_is_refused():
    with pytest.raises(LoadError, match="neither the rest nor a cell type.*--genotypes"):
        _read(_genotype_block())


@pytest.mark.parametrize("reference", ["rest", "C"])
def test_genotypes_for_a_cell_type_block_are_refused(reference):
    with pytest.raises(LoadError, match="leave out --genotypes"):
        _read(_cluster_block(reference), ("mut", "WT"))


def test_a_block_grouped_by_another_column_is_refused():
    with pytest.raises(LoadError, match="groups cells by 'cell_type'.*'leiden'"):
        _read(_genotype_block(groupby="cell_type"), ("mut", "WT"))


def test_a_block_for_an_unknown_cell_type_is_refused():
    stored = _cluster_block("C", groups=("A", "Z"))
    with pytest.raises(LoadError, match="'Z'"):
        _read(stored)


def test_a_block_missing_a_part_is_refused():
    stored = _genotype_block()
    del stored["pvals_adj"]
    with pytest.raises(LoadError, match="no pvals_adj"):
        _read(stored, ("mut", "WT"))


# --- writing -------------------------------------------------------------------


def _client() -> FakeClient:
    client = FakeClient({})
    client.tables["scrna_genes"] = [
        {"id": 50 + i, "dataset_id": 7, "gene_name": g} for i, g in enumerate(GENES)]
    return client


def _writer(client, tmp_path):
    return Writer(client, lambda: client, Marker(tmp_path / "m.json", wait_s=0))


def test_a_genotype_run_writes_its_comparisons_and_genes_but_no_markers(tmp_path):
    client = _client()
    _de.write(_writer(client, tmp_path), 7, _read(_genotype_block(), ("mut", "WT")), CELLS)
    (run,) = client.tables["scrna_de_runs"]
    assert (run["source"], run["status"]) == ("batch", "complete")
    rows = {r["cluster_id"]: r for r in client.tables["scrna_de"]}
    assert {k: rows["A"][k] for k in ("contrast", "group1", "group2", "group_kind", "n_group1",
                                      "n_group2", "tested", "n_genes_tested")} == {
        "contrast": "mut_vs_WT", "group1": "mut", "group2": "WT", "group_kind": "genotype",
        "n_group1": 2, "n_group2": 1, "tested": True, "n_genes_tested": 3}
    assert (rows["C"]["tested"], rows["C"]["n_genes_tested"]) == (False, 0)
    assert len(client.tables["scrna_de_genes"]) == 6
    assert not client.tables.get("scrna_cluster_stats")


def test_loading_the_same_block_again_writes_nothing(tmp_path):
    client = _client()
    result = _read(_genotype_block(), ("mut", "WT"))
    _de.write(_writer(client, tmp_path), 7, result, CELLS)
    before = {t: len(rows) for t, rows in client.tables.items()}
    _de.write(_writer(client, tmp_path), 7, result, CELLS)
    assert {t: len(rows) for t, rows in client.tables.items()} == before


def test_a_stopped_load_continues_in_the_same_run(tmp_path):
    client = _client()
    result = _read(_genotype_block(), ("mut", "WT"))
    _de.write(_writer(client, tmp_path), 7, result, CELLS)
    b = next(r for r in client.tables["scrna_de"] if r["cluster_id"] == "B")
    client.tables["scrna_de_genes"] = [g for g in client.tables["scrna_de_genes"]
                                       if g["de_id"] != b["id"]]
    _de.write(_writer(client, tmp_path), 7, result, CELLS)
    assert len(client.tables["scrna_de_runs"]) == 1
    assert len(client.tables["scrna_de"]) == 3
    assert len(client.tables["scrna_de_genes"]) == 6


def test_control_characters_in_the_method_are_not_sent_to_the_terminal():
    text = _de.describe(_read(_genotype_block(method="GLM\x1b[2J\x07"), ("mut", "WT")))
    assert "\x1b" not in text and "\x07" not in text


def test_the_summary_says_which_shape_and_what_wasnt_tested():
    text = _de.describe(_read(_genotype_block(), ("mut", "WT")))
    assert text.startswith("3 clusters each comparing mut with WT (")
    assert "1 not tested" in text
