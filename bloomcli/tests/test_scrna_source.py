"""`scrna hdf5 upload --origin/--accession/--citation/--group-attempt`: where a dataset came from,
and which combine attempt loaded it, are recorded on the dataset; a load never continues a
dataset recorded with other values. Without the options, nothing changes."""

from __future__ import annotations

import pytest
from scrna_fake_db import FakeClient
from scrna_fixtures import write_h5ad
from test_scrna_cli import _run
from test_scrna_run_id import CELLS, OPTIONS, _started, _writer, _writes

from bloomctl.scrna import _load
from bloomctl.scrna._writer import LoadError

PUBLIC = {"origin": "public", "accession": "GSE158761", "citation": "Gala et al. 2021"}


def _load_with(client, tmp_path, **kwargs):
    return _load.load(_writer(client, tmp_path), "Root atlas", 1, CELLS, "sha-1", OPTIONS,
                      create=True, **kwargs)


def _plan_with(client, tmp_path, **kwargs):
    return _load.plan(_writer(client, tmp_path), "Root atlas", 1, CELLS, "sha-1", OPTIONS,
                      create=True, **kwargs)


def _finished(client, **metadata):
    """A finished dataset from the same file."""
    _started(client, **metadata)
    client.tables["scrna_datasets"][-1].update(ingested_at="2026-12-01T00:00:00Z", n_cells=2)


def test_a_new_dataset_records_its_source(tmp_path):
    client = FakeClient()
    _load_with(client, tmp_path, source=PUBLIC)
    (dataset,) = client.tables["scrna_datasets"]
    assert dataset["metadata"]["source"] == PUBLIC
    assert dataset["ingested_at"], "the finish kept the record"


def test_without_a_source_nothing_is_recorded(tmp_path):
    client = FakeClient()
    _load_with(client, tmp_path, source=None)
    (dataset,) = client.tables["scrna_datasets"]
    assert "source" not in dataset["metadata"]


def test_only_the_values_given_are_recorded(tmp_path):
    client = FakeClient()
    _load_with(client, tmp_path, source={"origin": "hpi"})
    (dataset,) = client.tables["scrna_datasets"]
    assert dataset["metadata"]["source"] == {"origin": "hpi"}


def test_a_load_continues_a_dataset_with_the_same_source(tmp_path):
    client = FakeClient()
    _started(client, source=PUBLIC)
    assert _plan_with(client, tmp_path, source=PUBLIC) == _load.Plan("resume", 7)
    assert _load_with(client, tmp_path, source=PUBLIC)[2] == "resumed"


def test_a_source_the_run_link_wrote_is_compared_on_the_three_values_only(tmp_path):
    client = FakeClient()
    _finished(client, source={**PUBLIC, "experiment_name": "LRI", "rnaseq_run_id": 3})
    assert _load_with(client, tmp_path, source=PUBLIC)[2] == "already loaded"


@pytest.mark.parametrize("recorded, given, words", [
    ({"origin": "public"}, {"origin": "hpi"}, "origin 'public', not 'hpi'"),
    (None, {"origin": "public"}, "origin none, not 'public'"),
    (PUBLIC, {**PUBLIC, "accession": "GSE1"}, "accession 'GSE158761', not 'GSE1'"),
])
@pytest.mark.parametrize("finished", [False, True])
def test_a_different_source_is_refused(tmp_path, recorded, given, words, finished):
    client = FakeClient()
    (_finished if finished else _started)(client, **({} if recorded is None
                                                     else {"source": recorded}))
    for attempt in (_plan_with, _load_with):
        with pytest.raises(LoadError, match=words) as refused:
            attempt(client, tmp_path, source=given)
        assert "Root atlas_v2" in str(refused.value), "the message names a free name"
    assert _writes(client) == []


def test_a_load_without_a_source_continues_any_dataset_as_before(tmp_path):
    client = FakeClient()
    _started(client, source=PUBLIC)
    assert _load_with(client, tmp_path, source=None)[2] == "resumed"


def test_a_new_dataset_records_its_group_attempt(tmp_path):
    client = FakeClient()
    _load_with(client, tmp_path, group_attempt=12)
    (dataset,) = client.tables["scrna_datasets"]
    assert dataset["metadata"]["rnaseq_group_attempt"] == 12


def test_an_attempt_continues_its_own_dataset(tmp_path):
    client = FakeClient()
    _started(client, rnaseq_group_attempt=12)
    assert _load_with(client, tmp_path, group_attempt=12)[2] == "resumed"


@pytest.mark.parametrize("recorded, words", [(11, "for combine attempt 11"),
                                             (None, "outside a combine attempt")])
def test_an_attempt_refuses_a_dataset_it_did_not_start(tmp_path, recorded, words):
    client = FakeClient()
    _started(client, **({} if recorded is None else {"rnaseq_group_attempt": recorded}))
    for attempt in (_plan_with, _load_with):
        with pytest.raises(LoadError, match=f"{words}, not combine attempt 12"):
            attempt(client, tmp_path, group_attempt=12)
    assert _writes(client) == []


def test_the_options_reach_the_dataset(tmp_path, env, storage):
    result = _run("upload", "--yes", "--origin", "public", "--accession", "GSE158761",
                  "--citation", "Gala et al. 2021", "--group-attempt", "12",
                  str(write_h5ad(tmp_path / "d.h5ad")))
    assert result.exit_code == 0, result.output
    (dataset,) = env["client"].tables["scrna_datasets"]
    assert dataset["metadata"]["source"] == PUBLIC
    assert dataset["metadata"]["rnaseq_group_attempt"] == 12


def test_a_dry_run_shows_the_source(tmp_path, env):
    result = _run("upload", "--dry-run", "--origin", "public", "--accession", "GSE158761",
                  str(write_h5ad(tmp_path / "d.h5ad")))
    assert result.exit_code == 0, result.output
    assert "Source: public, GSE158761" in result.output
    assert env["client"].tables.get("scrna_datasets", []) == []


def test_an_unknown_origin_is_refused_before_signing_in(tmp_path, env):
    result = _run("upload", "--yes", "--origin", "other", str(write_h5ad(tmp_path / "d.h5ad")))
    assert result.exit_code == 2
    assert "'other' is not one of 'hpi', 'public'" in result.output
    assert env["client"].log == []


@pytest.mark.parametrize("flag", ["--accession", "--citation"])
def test_an_accession_or_citation_needs_an_origin(tmp_path, env, flag):
    result = _run("upload", "--yes", flag, "x", str(write_h5ad(tmp_path / "d.h5ad")))
    assert result.exit_code == 2
    assert f"{flag} needs --origin" in result.output


def test_a_run_and_a_combine_attempt_are_not_given_together(tmp_path, env):
    result = _run("upload", "--yes", "--run-id", "4", "--group-attempt", "12",
                  str(write_h5ad(tmp_path / "d.h5ad")))
    assert result.exit_code == 2
    assert "--run-id and --group-attempt" in result.output


@pytest.mark.parametrize("flags", [("--origin", "public"), ("--group-attempt", "12")])
def test_the_options_are_not_for_adding_labels(tmp_path, env, flags):
    result = _run("upload", "--name", "MYB41", "--species", "Arabidopsis", "--annotation",
                  "cell_type", "--yes", "--add-labels", "--facet", "sample", *flags,
                  str(write_h5ad(tmp_path / "d.h5ad")))
    assert result.exit_code == 2
    assert f"{flags[0]} is for loading a dataset, not --add-labels" in result.output
