"""`scrna hdf5 download --sample`: one library's cells from a combined dataset, with the clusters
and UMAP computed on the whole dataset, checked against the stored file's fingerprint first."""

from __future__ import annotations

import hashlib

import anndata as ad
import numpy as np
import pandas as pd
import pytest
from scrna_fake_db import database as FakeClient
from scrna_fixtures import gzipped
from test_scrna_cli import _run

from bloomctl.scrna import _object

ROW = {"id": 31, "name": "Gala 2021", "metadata": {"load_options": {"sample_column": "sample"}}}


def _combined(path, sample_column="sample"):
    """Four cells from two libraries that share a barcode, as the combine step names them."""
    obs = pd.DataFrame({
        sample_column: pd.Categorical(["rep1", "rep1", "rep10", "rep10"]),
        "barcode": ["AAAC-1", "GGTT-1", "AAAC-1", "CCGA-1"],
        "leiden": pd.Categorical(["0", "1", "0", "1"]),
    }, index=["rep1_AAAC-1", "rep1_GGTT-1", "rep10_AAAC-1", "rep10_CCGA-1"])
    data = ad.AnnData(X=np.arange(12, dtype=np.float32).reshape(4, 3), obs=obs,
                      var=pd.DataFrame(index=["g1", "g2", "g3"]))
    data.obsm["X_umap"] = np.array([[0, 0], [1, 1], [2, 2], [3, 3]], dtype=np.float32)
    data.uns["cellranger_metrics"] = {"rep1": {"cells": 2}, "rep10": {"cells": 2}}
    data.uns["qc_summary"] = {"rep1": {"q30": 0.9}, "rep10": {"q30": 0.8}}
    data.write_h5ad(path)
    return path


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


def test_only_that_librarys_cells_are_written(tmp_path, stored):
    out = tmp_path / "rep1.h5ad"
    result = _run("download", "Gala 2021", "--sample", "rep1", "--out", str(out))
    assert result.exit_code == 0, result.output
    got = ad.read_h5ad(out)
    assert list(got.obs_names) == ["rep1_AAAC-1", "rep1_GGTT-1"]
    assert list(got.obs["leiden"]) == ["0", "1"], "the combined clusters are kept"
    assert got.obsm["X_umap"].tolist() == [[0, 0], [1, 1]], "the combined UMAP is kept"


def test_a_name_that_starts_another_is_not_matched(tmp_path, stored):
    out = tmp_path / "rep1.h5ad"
    _run("download", "Gala 2021", "--sample", "rep1", "--out", str(out))
    assert "rep10" not in set(ad.read_h5ad(out).obs["sample"])


def test_only_that_librarys_metrics_are_kept_and_the_subset_is_recorded(tmp_path, stored):
    out = tmp_path / "rep1.h5ad"
    _run("download", "Gala 2021", "--sample", "rep1", "--out", str(out))
    uns = ad.read_h5ad(out).uns
    assert uns["cellranger_metrics"] == {"rep1": {"cells": 2}}
    assert uns["qc_summary"] == {"rep1": {"q30": 0.9}}
    subset = uns["bloom_subset"]
    assert (subset["dataset"], subset["checksum"], subset["sample"]) == (31, stored, "rep1")
    assert "combined" in subset["note"]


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
    assert "already exists" in result.output
    assert out.read_bytes() == b"mine"


def test_a_corrupted_object_is_refused_before_subsetting(tmp_path, stored, storage):
    storage.objects[f"scrna/{_object.object_path(stored)}"] = gzipped(b"something else")
    out = tmp_path / "rep1.h5ad"
    result = _run("download", "31", "--sample", "rep1", "--out", str(out))
    assert result.exit_code == 1
    assert "does not match" in result.output
    assert list(tmp_path.glob("*rep1.h5ad*")) == []


def test_a_sample_needs_a_dataset(tmp_path, env):
    result = _run("download", "--checksum", "a" * 64, "--sample", "rep1")
    assert result.exit_code == 2
    assert "--sample needs a DATASET" in result.output
