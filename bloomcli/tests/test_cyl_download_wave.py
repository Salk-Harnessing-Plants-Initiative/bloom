"""`bloomctl cyl download --wave-number`: the query filter, the CLI wiring, and the manifest."""

from __future__ import annotations

import csv
import json

from click.testing import CliRunner
from test_download_metadata import SCAN
from test_download_session_resume import CREDS, _Client, _images

import bloomctl.auth as auth
import bloomctl.cyl.download as dl
from bloomctl._download import MANIFEST_NAME
from bloomctl.cli import cli

WAVE3 = {**SCAN, "scan_id": 30, "wave_id": 13, "wave_number": 3, "wave_name": "Wave 3"}


# --- the query fetch_scans builds --------------------------------------------


class _Query:
    """Records the PostgREST filter chain."""

    def __init__(self, calls):
        self.calls = calls

    def select(self, *a):
        return self

    def eq(self, column, value):
        self.calls.append(("eq", column, value))
        return self

    def gte(self, column, value):
        self.calls.append(("gte", column, value))
        return self

    def lte(self, column, value):
        self.calls.append(("lte", column, value))
        return self

    def limit(self, n):
        return self

    def execute(self):
        return type("R", (), {"data": []})()


class _TableClient:
    def __init__(self):
        self.calls = []

    def table(self, name):
        assert name == "cyl_scans_extended"
        return _Query(self.calls)


def _fetch(**kwargs):
    client = _TableClient()
    dl.fetch_scans(client, 12, **kwargs)
    return client.calls


def test_the_wave_is_filtered_with_the_age_range():
    calls = _fetch(wave_number=3)
    assert ("eq", "wave_number", 3) in calls
    assert ("gte", "plant_age_days", 0) in calls
    assert ("lte", "plant_age_days", 1000) in calls


def test_the_wave_is_filtered_with_a_plant_qr_code_and_the_age_range_stays_ignored():
    calls = _fetch(wave_number=3, plant_qr_code="QR-1", plant_age_min=7)
    assert ("eq", "wave_number", 3) in calls
    assert ("eq", "qr_code", "QR-1") in calls
    assert not any(c[0] in ("gte", "lte") for c in calls)


def test_no_wave_filter_without_a_wave():
    assert not any(c[1] == "wave_number" for c in _fetch())


def test_wave_zero_is_a_wave_not_no_wave():
    assert ("eq", "wave_number", 0) in _fetch(wave_number=0)


def test_the_wave_is_filtered_with_the_users_age_range():
    calls = _fetch(wave_number=3, plant_age_min=7, plant_age_max=14)
    assert ("eq", "wave_number", 3) in calls
    assert ("gte", "plant_age_days", 7) in calls
    assert ("lte", "plant_age_days", 14) in calls


# --- CLI wiring --------------------------------------------------------------


def _signed_in(monkeypatch, client=None, scans=(WAVE3,), seen=None):
    monkeypatch.setattr("bloomctl.credentials.load_credentials", lambda *a, **k: CREDS)
    monkeypatch.setattr(auth, "make_authed_client", lambda creds: client or _Client())

    def _fetch_scans(c, experiment_id, **k):
        if seen is not None:
            seen.append(k)
        return list(scans)

    monkeypatch.setattr(dl, "fetch_scans", _fetch_scans)
    monkeypatch.setattr(dl, "fetch_genotypes", lambda c, ids: {})
    monkeypatch.setattr(dl, "fetch_images", lambda c, scan_id: _images(2))


def _run(out, *args):
    return CliRunner().invoke(cli, ["cyl", "download", str(out), "--experiment-id", "42", *args])


def test_both_spellings_pass_the_wave_to_the_query(tmp_path, monkeypatch):
    for i, (flag, value) in enumerate(
        (("--wave-number", 3), ("--wave_number", 3), ("--wave-number", 0))
    ):
        seen = []
        _signed_in(monkeypatch, seen=seen)
        out = tmp_path / f"out{i}"
        res = _run(out, flag, str(value), "--meta-only")
        assert res.exit_code == 0, res.output
        assert seen[0]["wave_number"] == value, "wave 0 must reach the query as 0, not None"
        assert json.loads((out / MANIFEST_NAME).read_text())["wave_number"] == value


def test_meta_only_writes_the_wave_and_records_it(tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    monkeypatch.setattr(
        dl, "download_images", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no images"))
    )
    out = tmp_path / "out"
    res = _run(out, "--wave-number", "3", "--meta-only")
    assert res.exit_code == 0, res.output
    rows = list(csv.DictReader((out / "scans.csv").open()))
    assert [r["wave_number"] for r in rows] == ["3"]
    assert json.loads((out / MANIFEST_NAME).read_text())["wave_number"] == 3


def test_a_wave_with_no_scans_names_the_option_and_writes_nothing(tmp_path, monkeypatch):
    _signed_in(monkeypatch, scans=())
    out = tmp_path / "out"
    res = _run(out, "--wave-number", "7")
    assert res.exit_code != 0
    assert "No scans matched" in res.output
    assert "--wave-number" in res.output
    assert "bloomctl cyl waves list" in res.output
    assert not (out / MANIFEST_NAME).exists()
    assert not (out / "scans.csv").exists()


def test_a_wave_with_a_single_scan_is_a_usage_error_before_anything_else(tmp_path, monkeypatch):
    def _must_not_run(*a, **k):
        raise AssertionError("must not get this far")

    monkeypatch.setattr(dl, "ensure_writable", _must_not_run)
    monkeypatch.setattr("bloomctl.credentials.load_credentials", _must_not_run)
    monkeypatch.setattr(auth, "make_authed_client", _must_not_run)
    out = tmp_path / "out"
    for wave in ("3", "0"):  # wave 0 must not slip past as "no wave"
        res = CliRunner().invoke(
            cli, ["cyl", "download", str(out), "--scan-id", "5", "--wave-number", wave]
        )
        assert res.exit_code == 2, res.output
        assert "--wave-number" in res.output and "--scan-id" in res.output
        assert not out.exists()


# --- the wave in the manifest ------------------------------------------------


def test_another_wave_into_the_same_directory_is_refused(tmp_path, monkeypatch):
    out = tmp_path / "out"
    _signed_in(monkeypatch)
    assert _run(out, "--wave-number", "2").exit_code == 0
    before = {p: (out / p).read_bytes() for p in (MANIFEST_NAME, "scans.csv")}
    res = _run(out, "--wave-number", "3")
    assert res.exit_code != 0
    assert "wave_number was 2, now 3" in res.output
    assert {p: (out / p).read_bytes() for p in before} == before, "a refused run changes nothing"


def test_a_whole_experiment_run_into_a_wave_directory_is_refused(tmp_path, monkeypatch):
    out = tmp_path / "out"
    _signed_in(monkeypatch)
    assert _run(out, "--wave-number", "3").exit_code == 0
    res = _run(out)
    assert res.exit_code != 0
    assert "wave_number was 3, now None" in res.output


def _old_manifest(out):
    """A directory filled by a bloomctl from before --wave-number: six selector keys."""
    (out / "images").mkdir(parents=True)
    old = {
        "experiment_id": 42,
        "scan_id": None,
        "plant_qr_code": None,
        "plant_age_min": 0,
        "plant_age_max": 1000,
        "limit": 100000,
        "method": "cyl",
    }
    (out / MANIFEST_NAME).write_text(json.dumps(old))


def test_a_wave_into_an_old_whole_experiment_directory_is_refused(tmp_path, monkeypatch):
    out = tmp_path / "out"
    _old_manifest(out)
    _signed_in(monkeypatch)
    res = _run(out, "--wave-number", "3")
    assert res.exit_code != 0
    assert "wave_number was None, now 3" in res.output


def test_an_old_directory_still_resumes_without_a_wave(tmp_path, monkeypatch):
    out = tmp_path / "out"
    _old_manifest(out)
    _signed_in(monkeypatch)
    res = _run(out)
    assert res.exit_code == 0, res.output


def test_the_same_wave_resumes_without_fetching_present_frames(tmp_path, monkeypatch):
    out = tmp_path / "out"
    _signed_in(monkeypatch, client=_Client(budget=1))
    assert _run(out, "--wave-number", "3").exit_code != 0, "partial first run"

    fresh = _Client()
    _signed_in(monkeypatch, client=fresh)
    res = _run(out, "--wave-number", "3")
    assert res.exit_code == 0, res.output
    assert fresh.bucket.calls == 1, "only the frame that had failed is fetched"
    assert [p.name for p in (out / "images").iterdir()] == ["Wave3"]
