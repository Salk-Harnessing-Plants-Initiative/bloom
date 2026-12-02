"""`bloomctl cyl waves list`: an experiment's waves with their scan counts (mocked client)."""

from __future__ import annotations

import json

from click.testing import CliRunner

import bloomctl.auth as auth
import bloomctl.cyl._experiment as exp
import bloomctl.cyl.download as dl
import bloomctl.cyl.waves as waves
from bloomctl.cli import cli
from bloomctl.credentials import Credentials

AGE_NOTE = "scans with no recorded plant age are not counted, and a download without"

# cyl_waves rows, out of order, with a wave that has no number or name.
WAVES = [
    {"id": 22, "number": 2, "name": "Wave 2"},
    {"id": 99, "number": None, "name": None},
    {"id": 11, "number": 1, "name": "Wave 1"},
]
COUNTS = {11: 40, 22: 35, 99: 5}  # by wave id


class _Query:
    def __init__(self, client, table):
        self.client = client
        self.table = table
        self.filters = {}
        self.count_mode = None

    def select(self, *a, count=None):
        self.count_mode = count
        return self

    def eq(self, column, value):
        self.filters[("eq", column)] = value
        return self

    def gte(self, column, value):
        self.filters[("gte", column)] = value
        return self

    def lte(self, column, value):
        self.filters[("lte", column)] = value
        return self

    def is_(self, column, value):
        self.filters[("is", column)] = value
        return self

    def limit(self, n):
        return self

    def execute(self):
        f = self.filters
        if self.table == "cyl_experiments":
            found = (
                f[("eq", "id")] in self.client.experiments and f.get(("is", "deleted_at")) == "null"
            )
            return type("R", (), {"data": [{"id": f[("eq", "id")]}] if found else []})()
        if self.table == "cyl_waves":
            assert f == {("eq", "experiment_id"): 12}
            return type("R", (), {"data": list(self.client.waves)})()
        assert self.table == "cyl_scans_extended" and self.count_mode == "exact"
        self.client.count_calls.append(dict(f))
        wave_id = f.get(("eq", "wave_id"))
        right = f.get(("gte", "plant_age_days")) == 0 and f.get(("lte", "plant_age_days")) == 1000
        count = self.client.counts.get(wave_id) if right and len(f) == 3 else 999_999
        return type("R", (), {"data": [], "count": count})()


class _Client:
    def __init__(self, waves=WAVES, counts=COUNTS, experiments=(12,)):
        self.waves = waves
        self.counts = counts
        self.experiments = experiments
        self.count_calls = []

    def table(self, name):
        return _Query(self, name)


def _signed_in(monkeypatch, client):
    monkeypatch.setattr(
        "bloomctl.credentials.load_credentials",
        lambda *a, **k: Credentials("https://x/api", "KEY", "u@s.edu", "pw"),
    )
    monkeypatch.setattr(auth, "make_authed_client", lambda creds: client)


def _list(*args):
    return CliRunner().invoke(cli, ["cyl", "waves", "list", *args])


# --- output ------------------------------------------------------------------


def test_json_lists_waves_in_order_with_their_counts(monkeypatch):
    _signed_in(monkeypatch, _Client())
    res = _list("--experiment-id", "12", "--json")
    assert res.exit_code == 0, res.output
    assert json.loads(res.stdout) == [
        {"wave_number": 1, "wave_name": "Wave 1", "scan_count": 40},
        {"wave_number": 2, "wave_name": "Wave 2", "scan_count": 35},
        {"wave_number": None, "wave_name": None, "scan_count": 5},
    ]
    assert AGE_NOTE in res.stderr


def test_csv_output(monkeypatch):
    _signed_in(monkeypatch, _Client())
    res = _list("--experiment-id", "12", "--output", "csv")
    assert res.exit_code == 0, res.output
    assert res.stdout.splitlines() == [
        "wave_number,wave_name,scan_count",
        "1,Wave 1,40",
        "2,Wave 2,35",
        ",,5",
    ]


def test_table_output(monkeypatch):
    _signed_in(monkeypatch, _Client())
    res = _list("--experiment-id", "12")
    assert res.exit_code == 0, res.output
    out = res.stdout
    for column in ("Wave", "Name", "Scans"):
        assert column in out
    assert out.index("Wave 1") < out.index("Wave 2")
    assert "40" in out and "35" in out
    assert "None" not in out, "a missing number or name is an empty cell"
    assert AGE_NOTE in res.stderr


def test_a_wave_with_no_scans_shows_zero(monkeypatch):
    _signed_in(monkeypatch, _Client(waves=[{"id": 11, "number": 1, "name": "W"}], counts={11: 0}))
    res = _list("--experiment-id", "12", "--json")
    assert json.loads(res.stdout) == [{"wave_number": 1, "wave_name": "W", "scan_count": 0}]


def test_counts_use_the_wave_id_and_the_download_age_range(monkeypatch):
    client = _Client()
    _signed_in(monkeypatch, client)
    assert _list("--experiment-id", "12", "--json").exit_code == 0
    assert {c[("eq", "wave_id")] for c in client.count_calls} == {11, 22, 99}
    for call in client.count_calls:
        assert call[("gte", "plant_age_days")] == 0
        assert call[("lte", "plant_age_days")] == 1000


def test_an_experiment_with_no_waves(monkeypatch):
    for args, expected in (
        ((), "No waves found."),
        (("--json",), "[]"),
        (("--output", "csv"), "wave_number,wave_name,scan_count"),
    ):
        _signed_in(monkeypatch, _Client(waves=[]))
        res = _list("--experiment-id", "12", *args)
        assert res.exit_code == 0, res.output
        assert res.stdout.strip() == expected
        assert AGE_NOTE not in res.stderr


def test_a_count_that_does_not_come_back_is_an_error(monkeypatch):
    _signed_in(monkeypatch, _Client(counts={11: 40, 22: None, 99: 5}))
    res = _list("--experiment-id", "12", "--json")
    assert res.exit_code != 0
    assert "wave 2" in res.output
    assert "[" not in res.stdout


# --- choosing the experiment -------------------------------------------------


def test_an_unknown_or_deleted_experiment_id_is_an_error(monkeypatch):
    _signed_in(monkeypatch, _Client(experiments=()))
    res = _list("--experiment-id", "999999")
    assert res.exit_code != 0
    assert "Experiment 999999 not found" in res.output


def test_an_experiment_chosen_by_name(monkeypatch):
    _signed_in(monkeypatch, _Client())
    seen = []

    def _search(client, query, species=None):
        seen.append((query, species))
        return [{"id": 12, "name": "Drought", "species_name": "Soybean", "created_at": None}]

    monkeypatch.setattr(exp, "search_experiments", _search)
    res = _list("--experiment-name", "drought", "--species", "Soybean", "--json")
    assert res.exit_code == 0, res.output
    assert seen == [("drought", "Soybean")]
    assert "Matched: Drought (Soybean) (id 12)" in res.stderr
    assert len(json.loads(res.stdout)) == 3


def test_a_name_with_no_match_or_several(monkeypatch):
    for rows, expected in (
        ([], "No experiment matches 'x'."),
        (
            [
                {"id": 6, "name": "x A", "species_name": "Soybean", "created_at": None},
                {"id": 18, "name": "x B", "species_name": "Soybean", "created_at": None},
            ],
            "narrow it (--species) or pass --experiment-id",
        ),
    ):
        _signed_in(monkeypatch, _Client())
        monkeypatch.setattr(exp, "search_experiments", lambda c, q, species=None, r=rows: r)
        res = _list("--experiment-name", "x")
        assert res.exit_code != 0
        assert expected in res.output


def test_selector_usage_errors_come_before_signing_in(monkeypatch):
    def _must_not_sign_in(*a, **k):
        raise AssertionError("must not sign in")

    monkeypatch.setattr("bloomctl.credentials.load_credentials", _must_not_sign_in)
    monkeypatch.setattr(auth, "make_authed_client", _must_not_sign_in)
    for args in (
        (),
        ("--experiment-id", "12", "--experiment-name", "x"),
        ("--experiment-id", "12", "--species", "Soybean"),
    ):
        res = _list(*args)
        assert res.exit_code == 2, (args, res.output)


def _table_rows(out):
    """Data rows of a rich table as lists of stripped cells (header and borders dropped)."""
    rows = [
        [cell.strip() for cell in line.strip().strip("│").split("│")]
        for line in out.splitlines()
        if line.strip().startswith("│")
    ]
    return [r for r in rows if r != ["Wave", "Name", "Scans"]]


def test_table_rows_hold_each_waves_cells_in_order(monkeypatch):
    _signed_in(monkeypatch, _Client())
    res = _list("--experiment-id", "12")
    assert res.exit_code == 0, res.output
    assert _table_rows(res.stdout) == [["1", "Wave 1", "40"], ["2", "Wave 2", "35"], ["", "", "5"]]


def test_the_count_window_is_the_download_default_window():
    """`waves list` counts what a download of that wave fetches, so the windows must agree."""
    import inspect

    options = {p.name: p.default for p in dl.download.params}
    assert (waves.AGE_MIN, waves.AGE_MAX) == (options["plant_age_min"], options["plant_age_max"])
    fetch = inspect.signature(dl.fetch_scans).parameters
    assert (waves.AGE_MIN, waves.AGE_MAX) == (
        fetch["plant_age_min"].default,
        fetch["plant_age_max"].default,
    )
