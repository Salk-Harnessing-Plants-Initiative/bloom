"""`bloomctl scrna de load DATASET FILE --key KEY [--genotypes G1 G2]`: adds a result from the
file a dataset was loaded from as one DE run of that dataset, end to end against fakes."""

from __future__ import annotations

import importlib

import h5py
import numpy as np
import pytest
from click.testing import CliRunner
from postgrest import APIError
from scrna_fake_db import database
from scrna_fixtures import write_h5ad

from bloomctl.cli import cli
from bloomctl.scrna import _object, _writer

de_module = importlib.import_module("bloomctl.scrna.de")

LOAD_OPTIONS = {"annotation": "cell_type", "sample_column": "sample", "umap_key": "X_umap",
                "source_column": None, "genotype_column": "genotype", "control": "WT",
                "constructs": None, "facets": None,
                "expression_units": "log1p normalised counts"}


def _block() -> dict:
    """mut vs WT within cell types A and B; B has no results."""
    def records(a, b, dtype):
        return np.rec.fromarrays([np.asarray(a, dtype=dtype), np.asarray(b, dtype=dtype)],
                                 names=["A", "B"])

    return {
        "params": {"groupby": "cell_type", "group": "mut nuclei of the same cluster",
                   "reference": "WT nuclei of the same cluster", "method": "NB GLM"},
        "names": records(["gene0", "gene1"], ["gene1", "gene0"], object),
        "logfoldchanges": records([1.5, -0.5], [np.nan] * 2, float),
        "pvals": records([1e-4, 0.3], [np.nan] * 2, float),
        "pvals_adj": records([1e-3, 0.4], [np.nan] * 2, float),
    }


@pytest.fixture
def h5ad(tmp_path):
    from anndata.io import write_elem

    path = write_h5ad(tmp_path / "myb41.h5ad", obs_columns={
        "cell_type": ["A", "A", "B"], "sample": ["S1", "S1", "S2"],
        "genotype": ["WT", "mut", "mut"]})
    with h5py.File(path, "a") as f:
        write_elem(f["uns"], "de_g", _block())
    return path


@pytest.fixture
def db(env, h5ad):
    """Dataset 7, loaded from the file, with its genes and genotypes."""
    client = database([{
        "id": 7, "name": "MYB41", "species_id": 1, "ingested_at": "2026-11-18T10:53:00Z",
        "source_checksum": _object.fingerprint_of(h5ad),
        "metadata": {"load_options": dict(LOAD_OPTIONS)}}])
    client.tables["scrna_genes"] = [
        {"id": 50 + j, "dataset_id": 7, "gene_name": f"gene{j}"} for j in range(4)]
    client.tables["scrna_genotypes"] = [
        {"id": 1, "dataset_id": 7, "name": "WT", "is_control": True, "construct": None},
        {"id": 2, "dataset_id": 7, "name": "mut", "is_control": False, "construct": None}]
    env["client"] = client
    return client


def _load(*args):
    return CliRunner().invoke(cli, ["scrna", "de", "load", *args])


def _genotype_load(dataset, path, *extra):
    return _load(dataset, str(path), "--key", "de_g", "--genotypes", "mut", "WT", *extra)


def test_a_genotype_result_is_loaded_into_the_dataset(db, h5ad):
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 0, result.output
    rows = {r["cluster_id"]: r for r in db.tables["scrna_de"]}
    assert {k: rows["A"][k] for k in ("contrast", "group_kind", "n_group1", "n_group2",
                                      "tested")} == {
        "contrast": "mut_vs_WT", "group_kind": "genotype", "n_group1": 1, "n_group2": 1,
        "tested": True}
    assert (rows["B"]["tested"], rows["B"]["n_group1"], rows["B"]["n_group2"]) == (False, 1, 0)
    assert len(db.tables["scrna_de_genes"]) == 2
    (run,) = db.tables["scrna_de_runs"]
    assert f"DE run {run['id']}" in result.output
    assert not db.tables.get("scrna_cluster_stats")


def test_the_dataset_can_be_named_instead_of_numbered(db, h5ad):
    assert _genotype_load("MYB41", h5ad, "--yes").exit_code == 0
    assert len(db.tables["scrna_de"]) == 2


def test_the_summary_comes_before_anything_is_written(db, h5ad):
    result = _genotype_load("7", h5ad, "--dry-run")
    assert result.exit_code == 0, result.output
    assert "2 clusters each comparing mut with WT (NB GLM-within-cluster)" in result.output
    assert "1 not tested" in result.output
    assert "  mut: mut nuclei of the same cluster" in result.output
    assert "  WT: WT nuclei of the same cluster" in result.output
    assert "Nothing was written" in result.output
    assert not db.tables.get("scrna_de_runs")


def test_a_file_the_dataset_wasnt_loaded_from_is_refused(db, h5ad):
    db.tables["scrna_datasets"][0]["source_checksum"] = "f" * 64
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 1
    assert "f" * 64 in result.output and "Nothing was written" in result.output
    assert not db.tables.get("scrna_de_runs")


def test_a_genotype_the_dataset_doesnt_record_is_refused(db, h5ad):
    db.tables["scrna_genotypes"] = db.tables["scrna_genotypes"][:1]
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 1
    assert "'mut'" in result.output and "WT" in result.output
    assert not db.tables.get("scrna_de_runs")


def test_genotypes_in_the_wrong_order_are_refused(db, h5ad):
    result = _load("7", str(h5ad), "--key", "de_g", "--genotypes", "WT", "mut", "--yes")
    assert result.exit_code == 1
    assert "--genotypes mut WT" in result.output and "Nothing was written" in result.output
    assert not db.tables.get("scrna_de_runs")


def test_a_genotype_result_without_genotypes_is_refused(db, h5ad):
    result = _load("7", str(h5ad), "--key", "de_g", "--yes")
    assert result.exit_code == 1 and "--genotypes" in result.output
    assert not db.tables.get("scrna_de_runs")


def test_a_missing_key_is_refused(db, h5ad):
    result = _load("7", str(h5ad), "--key", "nope", "--yes")
    assert result.exit_code == 1 and "uns['nope']" in result.output


def test_an_unknown_dataset_is_refused(db, h5ad):
    result = _genotype_load("8", h5ad, "--yes")
    assert result.exit_code == 1 and "no dataset 8" in result.output


def test_a_dataset_still_loading_is_refused(db, h5ad):
    db.tables["scrna_datasets"][0]["ingested_at"] = None
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 1 and "hasn't finished loading" in result.output


def test_a_dataset_loaded_without_bloomctl_is_refused(db, h5ad):
    db.tables["scrna_datasets"][0]["metadata"] = {}
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 1 and "cell-type column" in result.output


def test_a_reader_login_is_refused(db, h5ad, env):
    env["role"] = "bloom_user"
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 1 and "bloom_writer" in result.output


def test_the_pipeline_login_is_refused(db, h5ad, env):
    env["role"] = "bloom_workflows"
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 1 and "bloom_writer or bloom_admin" in result.output
    assert not db.tables.get("scrna_de_runs")


def test_a_declined_question_writes_nothing(db, h5ad, monkeypatch):
    monkeypatch.setattr(de_module, "_interactive", lambda: True)
    result = CliRunner().invoke(cli, ["scrna", "de", "load", "7", str(h5ad), "--key", "de_g",
                                      "--genotypes", "mut", "WT"], input="n\n")
    assert result.exit_code == 1 and "Nothing was written" in result.output
    assert not db.tables.get("scrna_de_runs")


def test_a_gene_the_dataset_doesnt_have_is_refused_before_any_run(db, h5ad):
    db.tables["scrna_genes"] = [g for g in db.tables["scrna_genes"] if g["gene_name"] != "gene1"]
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 1 and "'gene1'" in result.output
    assert not db.tables.get("scrna_de_runs")


def test_a_refused_write_stops_the_load_and_says_so(db, h5ad):
    db.fail(lambda op, table, payload: op == "insert" and table == "scrna_de_genes",
            APIError({"message": "permission denied", "code": "42501"}))
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 1
    assert "loading stopped" in result.output and "permission denied" in result.output


def test_an_interrupted_load_is_waited_out_on_the_next_run(db, h5ad):
    db.fail(lambda op, table, payload: op == "insert" and table == "scrna_de",
            KeyboardInterrupt(), commit=True)
    stopped = _genotype_load("7", h5ad, "--yes")
    assert stopped.exit_code == 1 and "interrupted" in stopped.output
    assert "wait about 6 minutes" in stopped.output
    again = _genotype_load("7", h5ad, "--yes")
    assert again.exit_code == 1 and "may still be finishing on the server" in again.output


def test_a_half_written_run_is_finished_by_running_it_again(db, h5ad):
    _genotype_load("7", h5ad, "--yes")
    (run,) = db.tables["scrna_de_runs"]
    db.tables["scrna_de_genes"] = db.tables["scrna_de_genes"][:1]
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 0, result.output
    assert f"DE run {run['id']} was already started" in result.output
    assert "anything it was missing has been added" in result.output
    assert len(db.tables["scrna_de_runs"]) == 1 and len(db.tables["scrna_de_genes"]) == 2


def test_without_a_terminal_it_needs_yes(db, h5ad):
    result = _genotype_load("7", h5ad)
    assert result.exit_code == 1 and "--yes" in result.output
    assert not db.tables.get("scrna_de_runs")


def test_loading_it_again_writes_nothing_and_says_so(db, h5ad):
    _genotype_load("7", h5ad, "--yes")
    before = {t: len(rows) for t, rows in db.tables.items()}
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 0, result.output
    assert "already" in result.output
    assert {t: len(rows) for t, rows in db.tables.items()} == before


def test_the_same_params_under_another_key_load_as_another_run(db, h5ad):
    from anndata.io import write_elem

    with h5py.File(h5ad, "a") as f:
        write_elem(f["uns"], "de_g_copy", _block())
    db.tables["scrna_datasets"][0]["source_checksum"] = _object.fingerprint_of(h5ad)
    assert _genotype_load("7", h5ad, "--yes").exit_code == 0
    result = _load("7", str(h5ad), "--key", "de_g_copy", "--genotypes", "mut", "WT", "--yes")
    assert result.exit_code == 0, result.output
    assert "already" not in result.output
    assert len(db.tables["scrna_de_runs"]) == 2 and len(db.tables["scrna_de_genes"]) == 4


def test_a_pending_write_is_waited_out_however_the_dataset_is_named(db, h5ad):
    marker = _writer.Marker(_writer.marker_path(_object.staging_dir(), "MYB41"))
    marker.record("inserting the DE run")
    result = _genotype_load("7", h5ad, "--yes")
    assert result.exit_code == 1 and "may still be finishing" in result.output
    assert not db.tables.get("scrna_de_runs")


def test_a_one_vs_rest_result_also_fills_the_cell_type_panel(db, h5ad):
    from anndata.io import write_elem

    block = _block()
    block["params"] = {"groupby": "cell_type", "reference": "rest", "method": "wilcoxon"}
    with h5py.File(h5ad, "a") as f:
        write_elem(f["uns"], "de_rest", block)
    db.tables["scrna_datasets"][0]["source_checksum"] = _object.fingerprint_of(h5ad)
    result = _load("7", str(h5ad), "--key", "de_rest", "--yes")
    assert result.exit_code == 0, result.output
    assert {r["contrast"] for r in db.tables["scrna_de"]} == {"A_vs_rest", "B_vs_rest"}
    assert {s["cluster_id"] for s in db.tables["scrna_cluster_stats"]} == {"A", "B"}
