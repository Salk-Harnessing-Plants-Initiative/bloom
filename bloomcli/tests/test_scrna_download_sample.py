"""`scrna hdf5 download --sample`: one library's cells from a combined dataset, with the clusters
and UMAP computed on the whole dataset, checked against the stored file's fingerprint first."""

from __future__ import annotations

import hashlib
import os

import anndata as ad
import h5py
import numpy as np
import pandas as pd
import pytest
import scipy.sparse as sp
from scrna_fake_db import database as FakeClient
from scrna_fixtures import gzipped
from test_scrna_cli import _run

from bloomctl.scrna import _object, _subset

ROW = {"id": 31, "name": "Gala 2021", "metadata": {"load_options": {"sample_column": "sample"}}}


def _combined(path, sample_column="sample", samples=("rep1", "rep1", "rep10", "rep10"),
              uns=None):
    """Four cells from two libraries that share a barcode, as the combine step names them."""
    obs = pd.DataFrame({
        sample_column: pd.Categorical(list(samples)),
        "barcode": ["AAAC-1", "GGTT-1", "AAAC-1", "CCGA-1"],
        "leiden": pd.Categorical(["0", "1", "2", "1"]),
    }, index=["rep1_AAAC-1", "rep1_GGTT-1", "rep10_AAAC-1", "rep10_CCGA-1"])
    data = ad.AnnData(X=sp.csr_matrix(np.arange(12, dtype=np.float32).reshape(4, 3)), obs=obs,
                      var=pd.DataFrame(index=["g1", "g2", "g3"]))
    data.layers["counts"] = sp.csr_matrix(np.arange(12, 24, dtype=np.float32).reshape(4, 3))
    data.obsm["X_umap"] = np.array([[0, 0], [1, 1], [2, 2], [3, 3]], dtype=np.float32)
    data.obsp["connectivities"] = sp.csr_matrix(np.ones((4, 4), dtype=np.float32))
    data.uns["neighbors"] = {"connectivities_key": "connectivities"}
    data.uns["leiden_colors"] = np.array(["#a00", "#0a0", "#00a"])
    data.uns.update(uns if uns is not None else {
        "cellranger_metrics": {"rep1": {"cells": 2}, "rep10": {"cells": 2}},
        "qc_summary": {"rep1": {"q30": 0.9}, "rep10": {"q30": 0.8}},
    })
    data.write_h5ad(path)
    return path


def _subset_of(tmp_path, sample="rep1", **kwargs):
    src = _combined(tmp_path / "src.h5ad", **kwargs)
    out = tmp_path / "out.h5ad"
    _subset.write_sample(src, out, sample, "sample", 31, "sha")
    return ad.read_h5ad(out)


def _stored(storage, tmp_path, **kwargs):
    raw = _combined(tmp_path / "src.h5ad", **kwargs).read_bytes()
    fingerprint = hashlib.sha256(raw).hexdigest()
    storage.objects[f"scrna/{_object.object_path(fingerprint)}"] = gzipped(raw)
    return fingerprint


@pytest.fixture
def stored(tmp_path, env, storage):
    fingerprint = _stored(storage, tmp_path)
    env["client"] = FakeClient([{**ROW, "source_checksum": fingerprint}])
    return fingerprint


# --- what the subset holds -----------------------------------------------------------------


def test_only_that_librarys_cells_are_written(tmp_path):
    got = _subset_of(tmp_path)
    assert list(got.obs_names) == ["rep1_AAAC-1", "rep1_GGTT-1"]
    assert list(got.obs["leiden"]) == ["0", "1"], "the combined clusters are kept"
    assert got.obsm["X_umap"].tolist() == [[0, 0], [1, 1]], "the combined UMAP is kept"


def test_matrix_and_layers_are_the_librarys_rows(tmp_path):
    got = _subset_of(tmp_path, sample="rep10")
    assert got.X.toarray().tolist() == [[6, 7, 8], [9, 10, 11]]
    assert got.layers["counts"].toarray().tolist() == [[18, 19, 20], [21, 22, 23]]


def test_the_neighbour_graph_is_dropped(tmp_path):
    got = _subset_of(tmp_path)
    assert len(got.obsp) == 0
    assert "neighbors" not in got.uns


def test_unused_clusters_and_their_colours_are_dropped(tmp_path):
    got = _subset_of(tmp_path, sample="rep10")
    assert list(got.obs["leiden"].cat.categories) == ["1", "2"]
    assert list(got.uns["leiden_colors"]) == ["#0a0", "#00a"]


def test_a_name_that_starts_another_is_not_matched(tmp_path):
    assert "rep10" not in set(_subset_of(tmp_path).obs["sample"])


def test_only_that_librarys_metrics_are_kept_and_the_subset_is_recorded(tmp_path):
    uns = _subset_of(tmp_path).uns
    assert uns["cellranger_metrics"] == {"rep1": {"cells": 2}}
    assert uns["qc_summary"] == {"rep1": {"q30": 0.9}}
    subset = uns["bloom_subset"]
    assert (subset["dataset"], subset["checksum"], subset["sample"], subset["sample_column"]) \
        == (31, "sha", "rep1", "sample")
    assert "whole dataset" in subset["note"]


def test_metrics_the_pipeline_writes_for_one_library_are_kept_as_they_are(tmp_path):
    uns = _subset_of(tmp_path, samples=["rep1"] * 4,
                     uns={"cellranger_metrics": {"cells": 4, "median_genes": 900},
                          "qc_summary": '{"q30": 0.9}'}).uns
    assert uns["cellranger_metrics"] == {"cells": 4, "median_genes": 900}
    assert uns["qc_summary"] == '{"q30": 0.9}'


def test_a_library_named_like_a_metric_does_not_trim_the_metrics(tmp_path):
    uns = _subset_of(tmp_path, samples=["cells"] * 2 + ["rep10"] * 2, sample="cells",
                     uns={"cellranger_metrics": {"cells": 4, "median_genes": 900}}).uns
    assert uns["cellranger_metrics"] == {"cells": 4, "median_genes": 900}


def test_numbers_and_composed_accents_match(tmp_path):
    got = _subset_of(tmp_path, samples=["Réplica"] * 2 + ["2"] * 2, sample="Réplica")
    assert got.n_obs == 2


def test_a_missing_library_value_does_not_break_the_listing(tmp_path):
    with pytest.raises(_subset.SubsetError, match="holds: rep1"):
        _subset_of(tmp_path, samples=["rep1", "rep1", None, None], sample="rep2")


def test_a_file_that_points_at_a_local_file_is_refused(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_bytes(b"TOKEN=abc123\n")
    src = _combined(tmp_path / "src.h5ad")
    with h5py.File(src, "a") as f:
        f["uns"].create_dataset("leak", shape=(13,), dtype="u1",
                                external=[(str(secret), 0, 13)])
    with pytest.raises(_subset.SubsetError, match="outside itself"):
        _subset.write_sample(src, tmp_path / "out.h5ad", "rep1", "sample", 31, "sha")
    assert not (tmp_path / "out.h5ad").exists()


def test_a_file_that_links_to_another_file_is_refused(tmp_path):
    src = _combined(tmp_path / "src.h5ad")
    with h5py.File(src, "a") as f:
        f["uns"]["elsewhere"] = h5py.ExternalLink(str(tmp_path / "other.h5"), "/")
    with pytest.raises(_subset.SubsetError, match="outside itself"):
        _subset.write_sample(src, tmp_path / "out.h5ad", "rep1", "sample", 31, "sha")


def test_a_file_anndata_cannot_read_is_a_message_not_a_traceback(tmp_path):
    src = tmp_path / "src.h5ad"
    with h5py.File(src, "w") as f:
        f.create_group("obs")
    with pytest.raises(_subset.SubsetError, match="could not be read"):
        _subset.write_sample(src, tmp_path / "out.h5ad", "rep1", "sample", 31, "sha")


# --- the command ---------------------------------------------------------------------------


def test_the_command_writes_the_subset_and_says_how_it_was_computed(tmp_path, stored):
    out = tmp_path / "rep1.h5ad"
    result = _run("download", "Gala 2021", "--sample", "rep1", "--out", str(out))
    assert result.exit_code == 0, result.output
    assert ad.read_h5ad(out).n_obs == 2
    assert "whole dataset" in result.output


def test_the_default_name_is_the_dataset_and_the_library(tmp_path, stored, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = _run("download", "31", "--sample", "rep10")
    assert result.exit_code == 0, result.output
    assert ad.read_h5ad(tmp_path / "Gala_2021_rep10.h5ad").n_obs == 2


def test_the_recorded_sample_column_is_used(tmp_path, env, storage):
    fingerprint = _stored(storage, tmp_path, sample_column="library")
    env["client"] = FakeClient([{**ROW, "source_checksum": fingerprint,
                                 "metadata": {"load_options": {"sample_column": "library"}}}])
    out = tmp_path / "rep1.h5ad"
    result = _run("download", "31", "--sample", "rep1", "--out", str(out))
    assert result.exit_code == 0, result.output
    assert ad.read_h5ad(out).n_obs == 2


def test_an_unknown_library_writes_nothing_and_lists_the_libraries(tmp_path, stored):
    out = tmp_path / "x.h5ad"
    result = _run("download", "31", "--sample", "rep2", "--out", str(out))
    assert result.exit_code == 1
    assert "rep2" in result.output and "rep1, rep10" in result.output
    assert list(tmp_path.glob("*x.h5ad*")) == []


def test_a_dataset_without_the_sample_column_writes_nothing(tmp_path, env, storage):
    fingerprint = _stored(storage, tmp_path, sample_column="library")
    env["client"] = FakeClient([{**ROW, "source_checksum": fingerprint}])
    out = tmp_path / "x.h5ad"
    result = _run("download", "31", "--sample", "rep1", "--out", str(out))
    assert result.exit_code == 1
    assert "no 'sample' column" in result.output
    assert list(tmp_path.glob("*x.h5ad*")) == []


def test_an_existing_file_is_not_overwritten(tmp_path, stored):
    out = tmp_path / "rep1.h5ad"
    out.write_bytes(b"mine")
    result = _run("download", "31", "--sample", "rep1", "--out", str(out))
    assert result.exit_code == 1
    assert "already exists" in result.output and "different file" not in result.output
    assert out.read_bytes() == b"mine"


def test_the_whole_file_already_at_the_destination_is_not_taken_for_the_subset(
        tmp_path, stored, storage):
    out = tmp_path / "rep1.h5ad"
    out.write_bytes(_object_bytes(storage, stored))
    result = _run("download", "31", "--sample", "rep1", "--out", str(out))
    assert result.exit_code == 1
    assert "already exists" in result.output


def test_a_failed_write_leaves_nothing_behind(tmp_path, stored, monkeypatch):
    def refuse(src, dst):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(os, "replace", refuse)
    result = _run("download", "31", "--sample", "rep1", "--out", str(tmp_path / "rep1.h5ad"))
    assert result.exit_code == 1
    assert list(tmp_path.glob("*rep1.h5ad*")) == []


def test_a_corrupted_object_is_refused_before_subsetting(tmp_path, stored, storage):
    storage.objects[f"scrna/{_object.object_path(stored)}"] = gzipped(b"something else")
    out = tmp_path / "rep1.h5ad"
    result = _run("download", "31", "--sample", "rep1", "--out", str(out))
    assert result.exit_code == 1
    assert "does not match" in result.output
    assert list(tmp_path.glob("*rep1.h5ad*")) == []


def _cells(env, *libraries):
    env["client"].tables["scrna_cells"] = [
        {"id": i, "dataset_id": 31, "replicate": name} for i, name in enumerate(libraries)]


def test_a_library_bloom_does_not_hold_is_refused_before_downloading(tmp_path, env, storage,
                                                                      stored):
    _cells(env, "rep1", "rep10")
    result = _run("download", "31", "--sample", "rep2", "--out", str(tmp_path / "x.h5ad"))
    assert result.exit_code == 1
    assert "no cell of library 'rep2'" in result.output
    assert "Nothing was downloaded" in result.output
    assert storage.requests == []


def test_a_library_bloom_holds_is_downloaded(tmp_path, env, stored):
    _cells(env, "rep1", "rep10")
    out = tmp_path / "rep1.h5ad"
    result = _run("download", "31", "--sample", "rep1", "--out", str(out))
    assert result.exit_code == 0, result.output
    assert ad.read_h5ad(out).n_obs == 2


def test_an_accent_typed_another_way_is_found_in_bloom(tmp_path, env, storage):
    fingerprint = _stored(storage, tmp_path, samples=["Re\u0301plica"] * 2 + ["2"] * 2)
    env["client"] = FakeClient([{**ROW, "source_checksum": fingerprint}])
    _cells(env, "Re\u0301plica", "2")
    result = _run("download", "31", "--sample", "R\u00e9plica", "--out", str(tmp_path / "r.h5ad"))
    assert result.exit_code == 0, result.output


def test_cells_that_record_no_library_leave_the_check_to_the_file(tmp_path, env, stored):
    _cells(env, None, None)
    out = tmp_path / "rep1.h5ad"
    result = _run("download", "31", "--sample", "rep1", "--out", str(out))
    assert result.exit_code == 0, result.output


def _cells_fail(env, code):
    from postgrest import APIError
    env["client"].fail(lambda op, table, payload: table == "scrna_cells",
                       APIError({"message": "boom", "code": code, "details": None,
                                 "hint": None}), times=2)


def test_a_check_bloom_cannot_finish_in_time_is_left_to_the_file(tmp_path, env, stored):
    _cells(env, "rep1", "rep10")
    _cells_fail(env, "57014")
    out = tmp_path / "rep1.h5ad"
    result = _run("download", "31", "--sample", "rep1", "--out", str(out))
    assert result.exit_code == 0, result.output
    assert "took too long" in result.output
    assert ad.read_h5ad(out).n_obs == 2


def test_a_library_missing_from_the_file_is_still_refused_after_a_slow_check(
        tmp_path, env, stored):
    _cells_fail(env, "57014")
    result = _run("download", "31", "--sample", "rep2", "--out", str(tmp_path / "x.h5ad"))
    assert result.exit_code == 1
    assert "holds no library 'rep2'" in result.output


def test_any_other_failure_of_the_check_stops_the_download(tmp_path, env, storage, stored):
    _cells_fail(env, "42501")
    result = _run("download", "31", "--sample", "rep1", "--out", str(tmp_path / "x.h5ad"))
    assert result.exit_code == 1
    assert "Could not read cells from Bloom" in result.output
    assert storage.requests == []


def test_a_sample_needs_a_dataset(tmp_path, env):
    result = _run("download", "--checksum", "a" * 64, "--sample", "rep1")
    assert result.exit_code == 2
    assert "--sample needs a DATASET" in result.output


def _object_bytes(storage, fingerprint):
    import gzip
    return gzip.decompress(storage.objects[f"scrna/{_object.object_path(fingerprint)}"])
