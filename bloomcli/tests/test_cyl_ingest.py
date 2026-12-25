"""bloomctl cyl ingest-result — envelope helpers + command wiring (mocked client)."""

import io
import json
import re
from pathlib import Path

import pytest
from click.testing import CliRunner
from sleap_roots_contracts import RUN_MANIFEST_FILENAME, RunManifest

import bloomctl.cli as climod
import bloomctl.cyl.ingest as ing
from bloomctl.cli import cli

FIXTURE = Path(__file__).parent / "fixtures" / "scan0K9E8BI.result.json"
ENVELOPE = json.loads(FIXTURE.read_text(encoding="utf-8"))
REPO_ROOT = Path(__file__).resolve().parents[2]

PREDICTIONS_DIR = Path(__file__).parent / "fixtures" / "predictions_scan0K9E8BI"
SCAN_KEY = "scan0K9E8BI"

RESULT_OK = {"source_id": 55, "scan_id": 7, "trait_count": 2, "blob_count": 0, "was_noop": False}
# The RPC returns a null scan_id on a no-op re-delivery (cyl-trait-writeback).
RESULT_NOOP = {
    "source_id": 55,
    "scan_id": None,
    "trait_count": 0,
    "blob_count": 0,
    "was_noop": True,
}

# The exact RAISE EXCEPTION substrings from the RPC migration
# (supabase/migrations/20260831130000_cyl_writeback_contract_a7.sql), with the
# `%` placeholders interpolated as Postgres would deliver them.
RPC_ERRORS = [
    "invalid envelope: expected a JSON object",
    "invalid envelope: missing provenance object",
    "invalid envelope: missing provenance.inputs object",
    "invalid envelope: traits must be an array",
    "invalid envelope: blobs must be an array",
    "contract_version mismatch: got 0.0.0, pinned 0.1.0a7 (single leading v ignored)",
    "empty or absent idempotency_key",
    "invalid envelope: missing provenance.scan_key",
    "trait scan_key disagrees with provenance.scan_key",
    "blob scan_key disagrees with provenance.scan_key",
    "no image_ids: cannot resolve a scan",
    "non-numeric image_id in inputs.image_ids",
    "unresolvable image_ids: matched 1 of 2 to a scan",
    "image_ids resolve to 2 scans, expected exactly 1",
    "non-scan-grain trait rejected (grain=image)",
    "invalid trait: missing name",
    "invalid blob: file_size must be an integer, got foo",
]


def _api_error(message, code="P0001"):
    """A genuine postgrest.APIError, as raised by client.rpc(...).execute()."""
    from postgrest import APIError

    return APIError({"message": message, "code": code, "details": None, "hint": None})


@pytest.fixture(autouse=True)
def _clear_argo_workflow_name_env(monkeypatch):
    """Every test starts with ARGO_WORKFLOW_NAME unset, regardless of the
    ambient shell — deterministic for the many pre-existing tests that don't
    care about it, and every test that DOES care sets it explicitly via
    monkeypatch.setenv (auto-reverted)."""
    monkeypatch.delenv("ARGO_WORKFLOW_NAME", raising=False)


# --- 3.x pure helpers -------------------------------------------------------


def test_load_envelope_from_path():
    data = ing.load_envelope(str(FIXTURE))
    assert data["provenance"]["scan_key"] == "scan0K9E8BI"


def test_load_envelope_from_stdin():
    data = ing.load_envelope("-", stdin=io.StringIO(FIXTURE.read_text(encoding="utf-8")))
    assert data == ENVELOPE


def test_load_envelope_missing_file(tmp_path):
    with pytest.raises(ing.EnvelopeError):
        ing.load_envelope(str(tmp_path / "nope.json"))


def test_load_envelope_invalid_json(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{ not json", encoding="utf-8")
    with pytest.raises(ing.EnvelopeError):
        ing.load_envelope(str(bad))


def test_load_envelope_empty_stdin():
    with pytest.raises(ing.EnvelopeError):
        ing.load_envelope("-", stdin=io.StringIO("   \n"))


def test_validate_accepts_fixture():
    ing.validate_envelope(ENVELOPE)  # must not raise


def test_validate_rejects_malformed():
    with pytest.raises(ing.EnvelopeValidationError) as excinfo:
        ing.validate_envelope({"provenance": {}, "traits": []})
    assert "valid" in str(excinfo.value).lower()


def test_validate_error_is_not_raw_pydantic():
    # The command surfaces its own error type, not pydantic's ValidationError.
    from pydantic import ValidationError

    with pytest.raises(ing.EnvelopeValidationError) as excinfo:
        ing.validate_envelope({"traits": []})
    assert not isinstance(excinfo.value, ValidationError)


def test_summarize_ingested_names_source_and_counts():
    s = ing.summarize_result(RESULT_OK)
    assert "55" in s
    assert "already" not in s.lower()


def test_summarize_source_only_zero_counts():
    s = ing.summarize_result(
        {"source_id": 9, "scan_id": 7, "trait_count": 0, "blob_count": 0, "was_noop": False}
    )
    assert "0" in s
    assert "already" not in s.lower()


def test_summarize_noop_is_benign_and_tolerates_null_scan():
    s = ing.summarize_result(RESULT_NOOP)  # scan_id is None
    assert "already ingested" in s.lower()
    assert "55" in s


@pytest.mark.parametrize("msg", RPC_ERRORS)
def test_map_rpc_error_covers_every_rpc_string(msg):
    out = ing.map_rpc_error(msg, profile="prod")
    assert out  # non-empty
    assert msg in out  # original message preserved (never swallowed)


def test_map_rpc_error_scan_resolution_is_actionable():
    out = ing.map_rpc_error("unresolvable image_ids: matched 1 of 2 to a scan", profile="staging")
    assert "cyl_images" in out
    assert "staging" in out


def test_map_rpc_error_non_numeric_is_scan_resolution():
    out = ing.map_rpc_error("non-numeric image_id in inputs.image_ids", profile="prod")
    assert "cyl_images" in out


def test_map_rpc_error_unknown_passes_through_verbatim():
    assert ing.map_rpc_error("something totally unknown") == "something totally unknown"


def test_map_rpc_error_none_does_not_crash():
    out = ing.map_rpc_error(None)
    assert out  # some non-empty fallback


# --- 4.x command wiring -----------------------------------------------------


def test_call_insert_envelope_builds_rpc_call():
    captured = {}

    class _RPC:
        def execute(self):
            return type("R", (), {"data": RESULT_OK})()

    class _Client:
        def rpc(self, name, params):
            captured["name"] = name
            captured["params"] = params
            return _RPC()

    out = ing.call_insert_envelope(_Client(), ENVELOPE)
    assert out == RESULT_OK
    assert captured["name"] == "insert_cyl_result_envelope"
    assert captured["params"] == {"envelope": ENVELOPE}


# --- fix-cyl-pipeline-run-scan-status: ARGO_WORKFLOW_NAME threading ---------


def test_call_insert_envelope_includes_argo_workflow_name_when_given():
    captured = {}

    class _RPC:
        def execute(self):
            return type("R", (), {"data": RESULT_OK})()

    class _Client:
        def rpc(self, name, params):
            captured["params"] = params
            return _RPC()

    ing.call_insert_envelope(_Client(), ENVELOPE, argo_workflow_name="wf-abc")
    assert captured["params"] == {"envelope": ENVELOPE, "p_argo_workflow_name": "wf-abc"}


def test_call_insert_envelope_omits_the_key_when_argo_workflow_name_is_none():
    captured = {}

    class _RPC:
        def execute(self):
            return type("R", (), {"data": RESULT_OK})()

    class _Client:
        def rpc(self, name, params):
            captured["params"] = params
            return _RPC()

    ing.call_insert_envelope(_Client(), ENVELOPE, argo_workflow_name=None)
    assert "p_argo_workflow_name" not in captured["params"]


def test_reconcile_unresolved_scans_sends_the_real_rpc_shape():
    """Review round 5 finding: every existing test of reconcile_unresolved_scans monkeypatches
    the function away wholesale, so a typo in the RPC name or either parameter's key would go
    undetected until a live/E2E run — the same class of bug that already broke this exact area
    twice (the wrong-RPC map_rpc_error mismapping, the round-3 overload bug). Pins the actual
    call shape the way test_call_insert_envelope_*_when_given already does for the sibling RPC."""
    captured = {}

    class _RPC:
        def execute(self):
            return type("R", (), {"data": 3})()

    class _Client:
        def rpc(self, name, params):
            captured["name"] = name
            captured["params"] = params
            return _RPC()

    count = ing.reconcile_unresolved_scans(_Client(), "wf-abc")

    assert captured["name"] == "fail_cyl_pipeline_run_scans_without_result"
    assert captured["params"] == {
        "p_argo_workflow_name": "wf-abc",
        "p_error_message": "no result produced for this scan by write-back",
    }
    assert count == 3


def test_reconcile_unresolved_scans_passes_a_caller_supplied_error_message():
    captured = {}

    class _RPC:
        def execute(self):
            return type("R", (), {"data": 1})()

    class _Client:
        def rpc(self, name, params):
            captured["params"] = params
            return _RPC()

    ing.reconcile_unresolved_scans(_Client(), "wf-abc", error_message="custom cause")

    assert captured["params"]["p_error_message"] == "custom cause"


def test_reconcile_unresolved_scans_returns_zero_when_rpc_returns_none():
    class _RPC:
        def execute(self):
            return type("R", (), {"data": None})()

    class _Client:
        def rpc(self, name, params):
            return _RPC()

    assert ing.reconcile_unresolved_scans(_Client(), "wf-abc") == 0


def test_resolve_argo_workflow_name_reads_the_env_var(monkeypatch):
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "sleap-roots-pipeline-abc123")
    assert ing.resolve_argo_workflow_name() == "sleap-roots-pipeline-abc123"


def test_resolve_argo_workflow_name_returns_none_when_unset():
    assert ing.resolve_argo_workflow_name() is None


def test_resolve_argo_workflow_name_returns_none_when_empty(monkeypatch):
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "")
    assert ing.resolve_argo_workflow_name() is None


def test_resolve_argo_workflow_name_is_the_stripped_run_identity(monkeypatch):
    """One run identity everywhere (bloom #934): the same stripped value the run manifest is
    resolved with, so status updates and reconciliation target the same workflow name."""
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", " wf-x\n")
    assert ing.resolve_argo_workflow_name() == "wf-x"


def test_resolve_argo_workflow_name_treats_blank_as_unset(monkeypatch):
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "   ")
    assert ing.resolve_argo_workflow_name() is None


def test_ingest_one_envelope_threads_the_stripped_workflow_name(monkeypatch, tmp_path):
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", " wf-x\n")
    captured = {}

    def cap(client, env, **kw):
        captured.update(kw)
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", cap)
    envelope_path = tmp_path / "scan_1.result.json"
    envelope_path.write_text(json.dumps(ENVELOPE), encoding="utf-8")

    assert ing.ingest_one_envelope(object(), envelope_path).status == "ok"
    assert captured == {"argo_workflow_name": "wf-x"}


def test_ingest_one_envelope_threads_argo_workflow_name_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-batch-1")
    captured = {}

    def cap(client, env, **kw):
        captured.update(kw)
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", cap)
    envelope_path = tmp_path / "scan_1.result.json"
    envelope_path.write_text(json.dumps(ENVELOPE), encoding="utf-8")
    result = ing.ingest_one_envelope(object(), envelope_path)
    assert result.status == "ok"
    assert captured == {"argo_workflow_name": "wf-batch-1"}


def test_ingest_one_envelope_omits_argo_workflow_name_when_env_unset(tmp_path, monkeypatch):
    captured = {}

    def cap(client, env, **kw):
        captured.update(kw)
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", cap)
    envelope_path = tmp_path / "scan_1.result.json"
    envelope_path.write_text(json.dumps(ENVELOPE), encoding="utf-8")
    ing.ingest_one_envelope(object(), envelope_path)
    assert captured == {"argo_workflow_name": None}


class _FakeQuery:
    """Records the postgrest builder chain so a test can pin the exact query shape."""

    def __init__(self, record, rows, raises):
        self._record = record
        self._rows = rows
        self._raises = raises

    def select(self, cols):
        self._record["select"] = cols
        return self

    def eq(self, col, val):
        self._record.setdefault("eq", []).append((col, val))
        return self

    def limit(self, n):
        self._record["limit"] = n
        return self

    def execute(self):
        if self._raises is not None:
            raise self._raises
        rows = self._rows
        if callable(rows):
            # Per-key resolver, for batches where only some envelopes are already ingested (or
            # only some raise). Receives the key that was filtered on.
            rows = rows(dict(self._record.get("eq", [])).get("idempotency_key"))
        return type("_Resp", (), {"data": rows})()


class _Storage:
    def __init__(self, bucket):
        self.bucket = bucket

    def from_(self, name):
        assert name == "cyl-intermediates"
        return self.bucket


class _RecordingClient:
    """Fake Supabase client that records every `.table(...)` query it is asked for.

    `rows=[]` (the default) is the "not already ingested" answer — postgrest returns an empty
    list, never None, for a filter matching nothing. Tests needing the opposite pass
    `rows=[{"id": 1}]`.
    """

    def __init__(self, *, rows=None, raises=None, bucket=None):
        self.queries = []
        self._rows = [] if rows is None else rows
        self._raises = raises
        self.bucket = bucket
        self.storage = _Storage(bucket) if bucket is not None else None

    def table(self, name):
        record = {"table": name}
        self.queries.append(record)
        return _FakeQuery(record, self._rows, self._raises)


def _patch_authed(monkeypatch, client=None):
    """Patch `_authed_client` to a fake that can observe the idempotency-gate lookup.

    Defaults to a `_RecordingClient` answering "not already ingested". This used to be a bare
    `object()`, which meant `object().table(...)` raised AttributeError, `source_already_ingested`
    swallowed it via its fail-open catch, and every `--predictions-dir` test silently exercised
    the degraded branch instead of the real one — making the gate's mutants undetectable.
    """
    fake = _RecordingClient() if client is None else client
    monkeypatch.setattr(climod, "_authed_client", lambda profile: fake)
    return fake


def _patch_authed_no_db(monkeypatch):
    """The historical `object()` client — no `.table()`, so the gate's lookup raises.

    Used by the command-level fail-open test, which needs a client that cannot answer the
    gate at all. Everything else should use `_patch_authed`.
    """
    monkeypatch.setattr(climod, "_authed_client", lambda profile: object())


def test_cli_happy_path(monkeypatch):
    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code == 0, res.output
    assert "55" in res.output


def _capture_insert_kwargs(monkeypatch):
    captured = []

    def _insert(client, env, **kw):
        captured.append(kw)
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _insert)
    return captured


def test_cli_sends_a_padded_workflow_name_stripped(monkeypatch):
    """cyl-ingest-cli: the single-envelope command sends the same stripped run identity
    batch-ingest-result scopes and reconciles with (bloom #934)."""
    _patch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", " wf-a\n")
    captured = _capture_insert_kwargs(monkeypatch)

    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])

    assert res.exit_code == 0, res.output
    assert captured == [{"argo_workflow_name": "wf-a"}]


def test_cli_blank_workflow_name_omits_it(monkeypatch):
    _patch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "   ")
    captured = _capture_insert_kwargs(monkeypatch)

    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])

    assert res.exit_code == 0, res.output
    assert captured == [{"argo_workflow_name": None}]


def test_cli_reports_status_update_mismatch_as_a_failure(monkeypatch):
    """Same round-4 finding as ingest_one_envelope's — the single-envelope command
    must also surface a genuinely-successful write whose status linkage was
    silently skipped, rather than a clean exit 0."""
    _patch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-cli-mismatch")
    mismatched = {**RESULT_OK, "status_update_matched": False}
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: mismatched)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code != 0
    assert "not updated" in res.output


def test_cli_status_mismatch_message_does_not_assume_a_single_cause(monkeypatch):
    """Same human-review finding as ingest_one_envelope's — the single-envelope
    command's identical message must also not unconditionally assert the
    reconciliation-attempt explanation as the only possible cause."""
    _patch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-cli-mismatch-cause")
    mismatched = {**RESULT_OK, "status_update_matched": False}
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: mismatched)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code != 0
    assert "no row matched" in res.output.lower() or "no matching row" in res.output.lower()


def test_cli_sends_original_envelope_unchanged(monkeypatch):
    captured = {}

    def cap(client, env, **_kw):
        captured["env"] = env
        return RESULT_OK

    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", cap)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code == 0, res.output
    assert captured["env"] == ENVELOPE
    assert (
        captured["env"]["provenance"]["idempotency_key"]
        == ENVELOPE["provenance"]["idempotency_key"]
    )


def test_cli_noop_is_not_an_error(monkeypatch):
    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_NOOP)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code == 0, res.output
    assert "already ingested" in res.output.lower()


def test_cli_no_scan_is_actionable(monkeypatch):
    _patch_authed(monkeypatch)

    def boom(client, env, **_kw):
        raise _api_error("unresolvable image_ids: matched 1 of 2 to a scan")

    monkeypatch.setattr(ing, "call_insert_envelope", boom)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE), "-p", "staging"])
    assert res.exit_code != 0
    assert "cyl_images" in res.output


def test_cli_validation_fails_before_auth_or_call(monkeypatch):
    called = {"auth": False, "rpc": False}

    def mark_auth(profile):
        called["auth"] = True
        return object()

    def mark_rpc(client, env, **_kw):
        called["rpc"] = True
        return RESULT_OK

    monkeypatch.setattr(climod, "_authed_client", mark_auth)
    monkeypatch.setattr(ing, "call_insert_envelope", mark_rpc)
    # Model-required but RPC-ignored field removed -> gate must reject before any I/O.
    bad = json.loads(FIXTURE.read_text(encoding="utf-8"))
    del bad["provenance"]["params"]
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", "-"], input=json.dumps(bad))
    assert res.exit_code != 0
    assert not called["auth"]
    assert not called["rpc"]


def test_cli_bad_json_makes_no_call(monkeypatch, tmp_path):
    called = {"auth": False}
    monkeypatch.setattr(
        climod, "_authed_client", lambda p: called.__setitem__("auth", True) or object()
    )
    bad = tmp_path / "bad.json"
    bad.write_text("{ not json", encoding="utf-8")
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(bad)])
    assert res.exit_code != 0
    assert not called["auth"]


def test_cli_json_output(monkeypatch):
    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE), "--json"])
    assert res.exit_code == 0, res.output
    out = json.loads(res.output)
    assert out["source_id"] == 55
    assert out["was_noop"] is False


def test_cli_json_output_on_noop(monkeypatch):
    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_NOOP)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE), "--json"])
    assert res.exit_code == 0, res.output
    out = json.loads(res.output)
    assert out["was_noop"] is True
    assert out["source_id"] == 55


def test_cli_missing_credentials_hints_login(monkeypatch, tmp_path):
    import bloomctl.credentials as creds

    monkeypatch.setattr(creds, "default_config_dir", lambda: tmp_path / ".bloom")
    # Would raise if reached — proves creds fail before the RPC call.
    monkeypatch.setattr(
        ing, "call_insert_envelope", lambda c, e, **_kw: (_ for _ in ()).throw(AssertionError("reached"))
    )
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code != 0
    assert "login" in res.output.lower()


def test_cli_permission_denied_names_role(monkeypatch):
    _patch_authed(monkeypatch)

    def boom(client, env, **_kw):
        raise _api_error("permission denied for function insert_cyl_result_envelope", code="42501")

    monkeypatch.setattr(ing, "call_insert_envelope", boom)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code != 0
    assert "bloom_writer" in res.output or "EXECUTE" in res.output


def test_cli_blobs_pass_through_unchanged(monkeypatch):
    captured = {}

    def cap(client, env, **_kw):
        captured["env"] = env
        return RESULT_OK

    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", cap)
    env = json.loads(FIXTURE.read_text(encoding="utf-8"))
    env["blobs"] = [
        {
            "kind": "predictions_slp",
            "root_type": "primary",
            "scan_key": "scan0K9E8BI",
            "s3_location": "s3://bucket/scan0K9E8BI.primary.slp",
        }
    ]
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", "-"], input=json.dumps(env))
    assert res.exit_code == 0, res.output
    assert captured["env"]["blobs"] == env["blobs"]


def test_cli_stdin_end_to_end(monkeypatch):
    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    res = CliRunner().invoke(
        cli, ["cyl", "ingest-result", "-"], input=FIXTURE.read_text(encoding="utf-8")
    )
    assert res.exit_code == 0, res.output
    assert "55" in res.output


def test_cli_registration_in_help():
    res = CliRunner().invoke(cli, ["--help"])
    assert "cyl" in res.output
    sub = CliRunner().invoke(cli, ["cyl", "--help"])
    assert "ingest-result" in sub.output
    # download is grouped by data type under `cyl`, not at the top level.
    assert "download" in sub.output
    assert "download" not in cli.commands


# --- review follow-ups: spec-scenario gaps + robustness guards ---------------


@pytest.mark.parametrize("payload", ["[1, 2, 3]", '"just a string"', "42", "null"])
def test_load_envelope_rejects_non_object_json(payload):
    with pytest.raises(ing.EnvelopeError) as excinfo:
        ing.load_envelope("-", stdin=io.StringIO(payload))
    assert "object" in str(excinfo.value).lower()


def test_cli_non_object_json_makes_no_call(monkeypatch):
    called = {"auth": False, "rpc": False}
    monkeypatch.setattr(
        climod, "_authed_client", lambda p: called.__setitem__("auth", True) or object()
    )
    monkeypatch.setattr(
        ing,
        "call_insert_envelope",
        lambda c, e, **_kw: called.__setitem__("rpc", True) or RESULT_OK,
    )
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", "-"], input="[1, 2, 3]")
    assert res.exit_code != 0
    assert not called["auth"]
    assert not called["rpc"]


def test_cli_source_only_envelope_reports_zero_counts(monkeypatch):
    _patch_authed(monkeypatch)
    source_only = {
        "source_id": 9,
        "scan_id": 7,
        "trait_count": 0,
        "blob_count": 0,
        "was_noop": False,
    }
    monkeypatch.setattr(ing, "call_insert_envelope", lambda c, e, **_kw: source_only)
    env = json.loads(FIXTURE.read_text(encoding="utf-8"))
    env["traits"] = []
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", "-"], input=json.dumps(env))
    assert res.exit_code == 0, res.output
    assert "traits=0" in res.output
    assert "blobs=0" in res.output


def test_cli_unknown_rpc_error_surfaced_verbatim(monkeypatch):
    _patch_authed(monkeypatch)

    def boom(client, env, **_kw):
        raise _api_error("some brand new server error not in the match table")

    monkeypatch.setattr(ing, "call_insert_envelope", boom)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code != 0
    assert "some brand new server error not in the match table" in res.output


def test_cli_contract_version_mismatch_reports_both_versions(monkeypatch):
    _patch_authed(monkeypatch)

    def boom(client, env, **_kw):
        raise _api_error(
            "contract_version mismatch: got 0.0.0, pinned 0.1.0a7 (single leading v ignored)"
        )

    monkeypatch.setattr(ing, "call_insert_envelope", boom)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code != 0
    assert "0.0.0" in res.output
    assert "0.1.0a7" in res.output


def test_cli_non_dict_rpc_response_errors(monkeypatch):
    # If the RPC ever returns a non-object, fail cleanly (not a bare AttributeError).
    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda c, e, **_kw: None)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code != 0
    assert "unexpected rpc response" in res.output.lower()


def _current_migration_sql():
    """Read the current cyl write-back migration (highest timestamp wins)."""
    migrations = sorted((REPO_ROOT / "supabase" / "migrations").glob("*cyl_writeback*.sql"))
    if not migrations:
        pytest.skip("cyl write-back migration not found from this checkout")
    return migrations[-1].read_text(encoding="utf-8")


# The exact substrings map_rpc_error keys on to append an actionable hint. If the
# RPC reworded one of these, the hint would silently stop firing (the message
# still surfaces verbatim, but the actionable guidance is lost) — this test fails
# instead, forcing the two to be re-synced.
_MAP_RPC_ERROR_MARKERS = [
    "no image_ids",
    "unresolvable image_ids",
    "image_ids resolve to",
    "non-numeric image_id",
    "contract_version mismatch",
    "empty or absent idempotency_key",
    "disagrees with provenance.scan_key",
    "missing provenance.scan_key",
    "permission denied",
]


def test_map_rpc_error_markers_still_present_in_migration():
    sql = _current_migration_sql()
    # "permission denied" is a Postgres system error, not a RAISE in the migration.
    missing = [m for m in _MAP_RPC_ERROR_MARKERS if m != "permission denied" and m not in sql]
    assert not missing, f"map_rpc_error markers have drifted from the RPC migration: {missing}"


def test_map_rpc_error_raise_strings_are_never_swallowed():
    """Every literal RAISE EXCEPTION message in the migration round-trips verbatim."""
    for raw in re.findall(r"RAISE EXCEPTION\s+'([^']+)'", _current_migration_sql()):
        msg = raw.replace("%", "X")  # interpolate placeholders as Postgres would
        assert msg in ing.map_rpc_error(msg), f"RPC message swallowed: {raw!r}"


# --- 2.x manifest reading + BlobRef construction (bloom #407) ---------------


def test_load_predictions_manifest_reads_fixture():
    manifest = ing.load_predictions_manifest(PREDICTIONS_DIR, SCAN_KEY)
    assert manifest.scan_key == SCAN_KEY
    assert len(manifest.artifacts) == 2
    root_types = {a.root_type for a in manifest.artifacts}
    assert root_types == {"primary", "crown"}


def test_load_predictions_manifest_missing_file(tmp_path):
    with pytest.raises(ing.BlobConstructionError) as excinfo:
        ing.load_predictions_manifest(tmp_path, "no-such-scan")
    assert "no-such-scan.predictions.json" in str(excinfo.value)


def test_load_predictions_manifest_malformed_json(tmp_path):
    bad = tmp_path / "badscan.predictions.json"
    bad.write_text("{ not json", encoding="utf-8")
    with pytest.raises(ing.BlobConstructionError):
        ing.load_predictions_manifest(tmp_path, "badscan")


def test_load_predictions_manifest_fails_schema_validation(tmp_path):
    bad = tmp_path / "badscan.predictions.json"
    bad.write_text(json.dumps({"scan_key": "badscan", "artifacts": [{"root_type": "bogus"}]}))
    with pytest.raises(ing.BlobConstructionError):
        ing.load_predictions_manifest(tmp_path, "badscan")


def test_build_pending_blobs_from_manifest():
    manifest = ing.load_predictions_manifest(PREDICTIONS_DIR, SCAN_KEY)
    pending = ing.build_pending_blobs(manifest, PREDICTIONS_DIR, existing_blobs=[])
    assert len(pending) == 2
    by_root = {p.blob["root_type"]: p for p in pending}
    primary = by_root["primary"]
    assert primary.blob["kind"] == "predictions_slp"
    assert primary.blob["scan_key"] == SCAN_KEY
    assert primary.blob["checksum"] == (
        "032e90ea6effacbc3542381fecc1d72b09390077b1edb2ff0fabc26f7eed0044"
    )
    assert primary.blob["file_size"] == 32
    assert primary.blob["s3_location"] is None
    assert primary.blob["box_link"] is None
    assert primary.local_path == PREDICTIONS_DIR / "scan0K9E8BI.modelrice-primary.rootprimary.slp"


def test_build_pending_blobs_rejects_conflicting_existing_blob():
    manifest = ing.load_predictions_manifest(PREDICTIONS_DIR, SCAN_KEY)
    existing = [{"root_type": "primary", "scan_key": SCAN_KEY, "s3_location": "s3://already/there.slp"}]
    with pytest.raises(ing.BlobConstructionError) as excinfo:
        ing.build_pending_blobs(manifest, PREDICTIONS_DIR, existing_blobs=existing)
    assert "primary" in str(excinfo.value)
    assert SCAN_KEY in str(excinfo.value)


# --- 3.x checksum verification (bloom #407) ---------------------------------


def test_verify_blob_checksum_matches(tmp_path):
    p = tmp_path / "a.slp"
    p.write_bytes(b"hello")
    import hashlib

    ing.verify_blob_checksum(p, hashlib.sha256(b"hello").hexdigest())  # must not raise


def test_verify_blob_checksum_mismatch_names_both(tmp_path):
    p = tmp_path / "a.slp"
    p.write_bytes(b"hello")
    with pytest.raises(ing.BlobConstructionError) as excinfo:
        ing.verify_blob_checksum(p, "deadbeef")
    msg = str(excinfo.value)
    assert "deadbeef" in msg
    assert str(p) in msg


def test_verify_blob_checksum_missing_file(tmp_path):
    p = tmp_path / "does-not-exist.slp"
    with pytest.raises(ing.BlobConstructionError) as excinfo:
        ing.verify_blob_checksum(p, "deadbeef")
    assert str(p) in str(excinfo.value)


# --- 4.x upload + idempotency (bloom #407) ----------------------------------


def test_blob_object_path_is_a_plain_string_join():
    path = ing.blob_object_path("scan0K9E8BI", "idem123", "predictions_slp", "primary")
    assert path == "scan0K9E8BI/idem123/predictions_slp.primary.slp"
    assert "\\" not in path  # must never be a pathlib.Path (Windows backslash risk)


class _NotFoundBucket:
    """No object exists yet at any path."""

    def __init__(self):
        self.uploaded = {}

    def download(self, object_path):
        from storage3.exceptions import StorageApiError

        raise StorageApiError("Object not found", "404", 404)

    def upload(self, object_path, data):
        self.uploaded[object_path] = data


class _NotFoundStorage:
    def __init__(self, bucket):
        self.bucket = bucket

    def from_(self, name):
        assert name == "cyl-intermediates"
        return self.bucket


class _NotFoundClient:
    def __init__(self):
        self.bucket = _NotFoundBucket()
        self.storage = _NotFoundStorage(self.bucket)


def test_upload_blob_first_upload():
    client = _NotFoundClient()
    location, skipped = ing.upload_blob(client, PREDICTIONS_DIR / "scan0K9E8BI.modelrice-primary.rootprimary.slp", "some/path.slp", "032e90ea6effacbc3542381fecc1d72b09390077b1edb2ff0fabc26f7eed0044")
    assert skipped is False
    assert location == "some/path.slp"
    assert client.bucket.uploaded["some/path.slp"] == (
        PREDICTIONS_DIR / "scan0K9E8BI.modelrice-primary.rootprimary.slp"
    ).read_bytes()


class _ExistingBucket:
    """An object already exists at `object_path` with `existing_bytes`."""

    def __init__(self, object_path, existing_bytes):
        self.object_path = object_path
        self.existing_bytes = existing_bytes
        self.upload_called = False

    def download(self, object_path):
        if object_path == self.object_path:
            return self.existing_bytes
        from storage3.exceptions import StorageApiError

        raise StorageApiError("Object not found", "404", 404)

    def upload(self, object_path, data):
        self.upload_called = True


def test_upload_blob_skips_when_existing_checksum_matches():
    data = b"already uploaded bytes"
    checksum = __import__("hashlib").sha256(data).hexdigest()
    bucket = _ExistingBucket("some/path.slp", data)
    client = type("C", (), {"storage": type("S", (), {"from_": lambda self, n: bucket})()})()
    # local file content doesn't matter for a skip -- only the checksum comparison does
    location, skipped = ing.upload_blob(client, PREDICTIONS_DIR / "scan0K9E8BI.modelrice-primary.rootprimary.slp", "some/path.slp", checksum)
    assert skipped is True
    assert location == "some/path.slp"
    assert bucket.upload_called is False


def test_upload_blob_raises_on_path_collision():
    bucket = _ExistingBucket("some/path.slp", b"different existing bytes")
    client = type("C", (), {"storage": type("S", (), {"from_": lambda self, n: bucket})()})()
    with pytest.raises(ing.BlobConstructionError) as excinfo:
        ing.upload_blob(client, PREDICTIONS_DIR / "scan0K9E8BI.modelrice-primary.rootprimary.slp", "some/path.slp", "expectedchecksum")
    assert "some/path.slp" in str(excinfo.value)
    assert bucket.upload_called is False
    # The recovery must name an identity that can actually perform it: bloom_workflows holds
    # SELECT/INSERT/UPDATE on cyl-intermediates and no DELETE, so "delete the object" is not
    # self-service. An actionable error that names an impossible action is not actionable.
    message = str(excinfo.value).lower()
    assert "bloom_admin" in message
    # The premise must be stated as inference, not fact: the gate fails open, so "key absent"
    # and "could not check" are indistinguishable here. An operator who deletes a referenced
    # object on the strength of a false premise leaves its row resolving to a 404.
    assert "may belong" in message
    assert "confirm no row references this path" in message


def test_upload_pending_blobs_all_succeed():
    manifest = ing.load_predictions_manifest(PREDICTIONS_DIR, SCAN_KEY)
    pending = ing.build_pending_blobs(manifest, PREDICTIONS_DIR, existing_blobs=[])
    client = _NotFoundClient()
    report = ing.upload_pending_blobs(
        client, pending, scan_key=SCAN_KEY, idempotency_key="idem123"
    )
    assert report.all_ok
    assert len(report.outcomes) == 2
    assert not report.failed
    for outcome, p in zip(report.outcomes, pending):
        assert outcome.ok
        assert not outcome.skipped
        assert p.blob["s3_location"] == outcome.location


def test_upload_pending_blobs_one_failure_does_not_abort_the_batch():
    manifest = ing.load_predictions_manifest(PREDICTIONS_DIR, SCAN_KEY)
    pending = ing.build_pending_blobs(manifest, PREDICTIONS_DIR, existing_blobs=[])
    # corrupt the primary artifact's expected checksum so its verify step fails
    for p in pending:
        if p.blob["root_type"] == "primary":
            p.blob["checksum"] = "deliberately-wrong-checksum"
    client = _NotFoundClient()
    report = ing.upload_pending_blobs(
        client, pending, scan_key=SCAN_KEY, idempotency_key="idem123"
    )
    assert not report.all_ok
    assert len(report.failed) == 1
    assert report.failed[0].root_type == "primary"
    # the other (crown) blob still got uploaded -- one bad blob doesn't abort the batch
    crown_outcome = next(o for o in report.outcomes if o.root_type == "crown")
    assert crown_outcome.ok


# --- 5.x wire --predictions-dir into the command (bloom #407) ---------------


def test_cli_predictions_dir_omitted_pass_through_unchanged(monkeypatch):
    """Regression guard: omitting --predictions-dir must not change existing
    behavior at all (spec: 'No predictions-dir, envelope carrying blobs')."""
    captured = {}

    def cap(client, env, **_kw):
        captured["env"] = env
        return RESULT_OK

    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", cap)
    env = json.loads(FIXTURE.read_text(encoding="utf-8"))
    env["blobs"] = [
        {
            "kind": "predictions_slp",
            "root_type": "primary",
            "scan_key": "scan0K9E8BI",
            "s3_location": "s3://bucket/scan0K9E8BI.primary.slp",
        }
    ]
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", "-"], input=json.dumps(env))
    assert res.exit_code == 0, res.output
    assert captured["env"]["blobs"] == env["blobs"]


def test_cli_predictions_dir_constructs_and_uploads_blobs(monkeypatch):
    captured = {}

    def cap(client, env, **_kw):
        captured["env"] = env
        return RESULT_OK

    def fake_upload(client, pending, *, scan_key, idempotency_key):
        for p in pending:
            p.blob["s3_location"] = f"s3://x/{p.blob['root_type']}.slp"
        return ing.BlobUploadReport(
            [ing.BlobUploadOutcome(root_type=p.blob["root_type"], ok=True) for p in pending]
        )

    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", cap)
    monkeypatch.setattr(ing, "upload_pending_blobs", fake_upload)
    res = CliRunner().invoke(
        cli,
        ["cyl", "ingest-result", str(FIXTURE), "--predictions-dir", str(PREDICTIONS_DIR)],
    )
    assert res.exit_code == 0, res.output
    assert len(captured["env"]["blobs"]) == 2
    root_types = {b["root_type"] for b in captured["env"]["blobs"]}
    assert root_types == {"primary", "crown"}
    for b in captured["env"]["blobs"]:
        assert b["s3_location"] == f"s3://x/{b['root_type']}.slp"


def test_cli_predictions_dir_upload_failure_makes_no_rpc_call(monkeypatch):
    called = {"rpc": False}

    def mark_rpc(client, env, **_kw):
        called["rpc"] = True
        return RESULT_OK

    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", mark_rpc)

    def failing_upload(client, pending, *, scan_key, idempotency_key):
        return ing.BlobUploadReport(
            [
                ing.BlobUploadOutcome(root_type="primary", ok=False, error="boom"),
                ing.BlobUploadOutcome(root_type="crown", ok=True),
            ]
        )

    monkeypatch.setattr(ing, "upload_pending_blobs", failing_upload)
    res = CliRunner().invoke(
        cli,
        ["cyl", "ingest-result", str(FIXTURE), "--predictions-dir", str(PREDICTIONS_DIR)],
    )
    assert res.exit_code != 0
    assert not called["rpc"]
    assert "primary" in res.output
    assert "boom" in res.output


def test_cli_predictions_dir_conflicting_blob_makes_no_upload_or_rpc_call(monkeypatch):
    called = {"upload": False, "rpc": False}

    def mark_upload(client, pending, *, scan_key, idempotency_key):
        called["upload"] = True
        return ing.BlobUploadReport([])

    def mark_rpc(client, env, **_kw):
        called["rpc"] = True
        return RESULT_OK

    _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "upload_pending_blobs", mark_upload)
    monkeypatch.setattr(ing, "call_insert_envelope", mark_rpc)

    env = json.loads(FIXTURE.read_text(encoding="utf-8"))
    env["blobs"] = [
        {"kind": "predictions_slp", "root_type": "primary", "scan_key": "scan0K9E8BI",
         "s3_location": "s3://already/there.slp"}
    ]
    res = CliRunner().invoke(
        cli,
        ["cyl", "ingest-result", "-", "--predictions-dir", str(PREDICTIONS_DIR)],
        input=json.dumps(env),
    )
    assert res.exit_code != 0
    assert not called["upload"]
    assert not called["rpc"]


def test_cli_predictions_dir_missing_manifest_makes_no_call(monkeypatch, tmp_path):
    called = {"auth": False, "rpc": False}
    monkeypatch.setattr(
        climod, "_authed_client", lambda p: called.__setitem__("auth", True) or object()
    )
    monkeypatch.setattr(
        ing,
        "call_insert_envelope",
        lambda c, e, **_kw: called.__setitem__("rpc", True) or RESULT_OK,
    )
    res = CliRunner().invoke(
        cli,
        ["cyl", "ingest-result", str(FIXTURE), "--predictions-dir", str(tmp_path)],
    )
    assert res.exit_code != 0
    assert not called["rpc"]


# --- review follow-ups: PR #508 (bloom #407) -------------------------------


def test_cli_predictions_dir_missing_idempotency_key_fails_actionably(monkeypatch, tmp_path):
    """Regression: PredictionManifest's contract-level default ("") for
    idempotency_key means an envelope can validly omit it; --predictions-dir
    must fail fast with a readable message, not a raw KeyError/traceback."""
    called = {"rpc": False}
    monkeypatch.setattr(
        climod, "_authed_client", lambda p: called.__setitem__("auth", True) or object()
    )
    monkeypatch.setattr(
        ing,
        "call_insert_envelope",
        lambda c, e, **_kw: called.__setitem__("rpc", True) or RESULT_OK,
    )
    env = json.loads(FIXTURE.read_text(encoding="utf-8"))
    del env["provenance"]["idempotency_key"]
    res = CliRunner().invoke(
        cli,
        ["cyl", "ingest-result", "-", "--predictions-dir", str(PREDICTIONS_DIR)],
        input=json.dumps(env),
    )
    assert res.exit_code != 0
    assert not called["rpc"]
    assert "idempotency_key" in res.output
    # Must not be a raw traceback -- click.ClickException output starts with "Error:".
    assert "Traceback" not in res.output


def test_upload_pending_blobs_missing_root_type_key_is_recorded_not_raised():
    """A malformed PendingBlob (missing the 'root_type' key entirely) must be
    recorded as a failed outcome, not raise an uncaught KeyError that kills
    the whole batch -- the same 'one bad blob can't abort the batch'
    guarantee the docstring already promises for every other failure mode."""
    bad_blob = {
        "kind": "predictions_slp",
        "scan_key": SCAN_KEY,
        "checksum": "irrelevant",
        "file_size": 1,
        "s3_location": None,
        "box_link": None,
    }
    pending = [
        ing.PendingBlob(
            blob=bad_blob,
            local_path=PREDICTIONS_DIR / "scan0K9E8BI.modelrice-primary.rootprimary.slp",
        )
    ]
    client = _NotFoundClient()
    report = ing.upload_pending_blobs(
        client, pending, scan_key=SCAN_KEY, idempotency_key="idem123"
    )
    assert not report.all_ok
    assert len(report.failed) == 1
    assert "root_type" in report.failed[0].error


def test_upload_blob_reraises_non_404_storage_errors():
    """A non-404 StorageApiError (permission denied, timeout, 5xx) during the
    pre-upload existence check must propagate, not be silently reinterpreted
    as 'object doesn't exist' -- that would mask real infra/permission
    problems as ordinary first uploads."""
    from storage3.exceptions import StorageApiError

    class _ForbiddenBucket:
        def download(self, object_path):
            raise StorageApiError("permission denied", "403", 403)

        def upload(self, object_path, data):
            raise AssertionError("must not attempt upload after a non-404 existence-check error")

    client = type("C", (), {"storage": type("S", (), {"from_": lambda self, n: _ForbiddenBucket()})()})()
    with pytest.raises(StorageApiError):
        ing.upload_blob(
            client,
            PREDICTIONS_DIR / "scan0K9E8BI.modelrice-primary.rootprimary.slp",
            "some/path.slp",
            "irrelevant",
        )


def test_build_pending_blobs_rejects_path_traversal(tmp_path):
    """A manifest artifact whose slp_path escapes predictions_dir (e.g. a
    corrupted/malicious manifest pointing at ../../.. or an absolute path)
    must be rejected before any file is read or uploaded -- predict-produced
    manifests are trusted pipeline output today, but this is cheap
    defense-in-depth against a buggy or tampered manifest reaching a shared,
    multi-reader storage bucket."""
    manifest_dict = json.loads(
        (PREDICTIONS_DIR / "scan0K9E8BI.predictions.json").read_text()
    )
    manifest_dict["artifacts"][0]["slp_path"] = "../../../../etc/passwd"
    (tmp_path / "scan0K9E8BI.predictions.json").write_text(json.dumps(manifest_dict))
    manifest = ing.load_predictions_manifest(tmp_path, SCAN_KEY)
    with pytest.raises(ing.BlobConstructionError) as excinfo:
        ing.build_pending_blobs(manifest, tmp_path, existing_blobs=[])
    assert "slp_path" in str(excinfo.value) or "outside" in str(excinfo.value).lower()


def test_blob_object_path_rejects_path_separators_in_scan_key():
    with pytest.raises(ing.BlobConstructionError):
        ing.blob_object_path("scan/../evil", "idem123", "predictions_slp", "primary")


def test_blob_object_path_rejects_path_separators_in_idempotency_key():
    with pytest.raises(ing.BlobConstructionError):
        ing.blob_object_path("scan0K9E8BI", "idem/../evil", "predictions_slp", "primary")


# --- batch: pure helpers ------------------------------------------------------


def _envelope_for(scan_key):
    """A copy of the fixture envelope, re-keyed to `scan_key` (provenance + traits + idempotency)."""
    env = json.loads(FIXTURE.read_text(encoding="utf-8"))
    env["provenance"]["scan_key"] = scan_key
    env["provenance"]["idempotency_key"] = f"idem-{scan_key}"
    for t in env["traits"]:
        t["scan_key"] = scan_key
    return env


def _write_envelope(directory, scan_key):
    path = directory / f"{scan_key}.result.json"
    path.write_text(json.dumps(_envelope_for(scan_key)), encoding="utf-8")
    return path


def _write_run_manifest(directory, *, scan_keys, pipeline_run_id="wf-test", filename=None):
    """Write a valid RunManifest (bloom #678 — write-back's manifest-scoped discovery), under the
    legacy `run_manifest.json` name unless `filename` is given (bloom #934's per-run name)."""
    manifest = RunManifest(pipeline_run_id=pipeline_run_id, scan_keys=scan_keys)
    name = filename or RUN_MANIFEST_FILENAME
    (directory / name).write_text(manifest.model_dump_json(), encoding="utf-8")


def _write_per_run_manifest(directory, run_id, scan_keys):
    """The manifest a run identified by `run_id` resolves: `run_manifest.<run_id>.json`."""
    _write_run_manifest(
        directory,
        scan_keys=scan_keys,
        pipeline_run_id=run_id,
        filename=f"run_manifest.{run_id}.json",
    )


def test_discover_envelopes_returns_sorted_paths(tmp_path):
    _write_envelope(tmp_path, "scan_b")
    _write_envelope(tmp_path, "scan_a")
    discovered = ing.discover_envelopes(tmp_path, pipeline_run_id=None)
    assert [p.name for p in discovered.paths] == ["scan_a.result.json", "scan_b.result.json"]
    assert discovered.missing_scan_keys == []


def test_discover_envelopes_empty_dir_returns_empty_list(tmp_path):
    discovered = ing.discover_envelopes(tmp_path, pipeline_run_id=None)
    assert discovered.paths == []
    assert discovered.missing_scan_keys == []


def test_discover_envelopes_missing_dir_raises(tmp_path):
    with pytest.raises(ing.EnvelopeError):
        ing.discover_envelopes(tmp_path / "nope", pipeline_run_id=None)


def test_discover_envelopes_file_instead_of_dir_raises(tmp_path):
    f = tmp_path / "not_a_dir.txt"
    f.write_text("x", encoding="utf-8")
    with pytest.raises(ing.EnvelopeError):
        ing.discover_envelopes(f, pipeline_run_id=None)


def test_discover_envelopes_is_non_recursive(tmp_path):
    _write_envelope(tmp_path, "scan_top")
    nested = tmp_path / "subdir"
    nested.mkdir()
    _write_envelope(nested, "scan_nested")
    discovered = ing.discover_envelopes(tmp_path, pipeline_run_id=None)
    assert [p.name for p in discovered.paths] == ["scan_top.result.json"]


# --- batch: run_manifest.json-scoped discovery (bloom #678) ------------------


def test_discover_envelopes_scopes_to_run_manifest(tmp_path):
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")
    _write_run_manifest(tmp_path, scan_keys=["scan_1"])

    discovered = ing.discover_envelopes(tmp_path, pipeline_run_id=None)

    assert [p.name for p in discovered.paths] == ["scan_1.result.json"]


def test_discover_envelopes_no_run_manifest_is_fully_unscoped(tmp_path):
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")

    discovered = ing.discover_envelopes(tmp_path, pipeline_run_id=None)

    assert [p.name for p in discovered.paths] == ["scan_1.result.json", "scan_2.result.json"]
    assert discovered.missing_scan_keys == []


def test_discover_envelopes_missing_run_manifest_scan_key_is_reported(tmp_path):
    _write_envelope(tmp_path, "scan_1")
    _write_run_manifest(tmp_path, scan_keys=["scan_1", "scan_2"])

    discovered = ing.discover_envelopes(tmp_path, pipeline_run_id=None)

    assert [p.name for p in discovered.paths] == ["scan_1.result.json"]
    assert discovered.missing_scan_keys == ["scan_2"]


def test_discover_envelopes_excluded_file_logs_debug(tmp_path, caplog):
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")
    _write_run_manifest(tmp_path, scan_keys=["scan_1"])

    with caplog.at_level("DEBUG", logger="bloomctl.cyl.ingest"):
        ing.discover_envelopes(tmp_path, pipeline_run_id=None)

    debug_records = [r for r in caplog.records if r.levelname == "DEBUG"]
    assert len(debug_records) == 1
    assert "scan_2" in debug_records[0].message


def test_discover_envelopes_no_exclusion_logs_no_debug_line(tmp_path, caplog):
    _write_envelope(tmp_path, "scan_1")
    _write_run_manifest(tmp_path, scan_keys=["scan_1"])

    with caplog.at_level("DEBUG", logger="bloomctl.cyl.ingest"):
        ing.discover_envelopes(tmp_path, pipeline_run_id=None)

    assert [r for r in caplog.records if r.levelname == "DEBUG"] == []


def test_discover_envelopes_multiple_excluded_files_log_one_aggregated_line(tmp_path, caplog):
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")
    _write_envelope(tmp_path, "scan_3")
    _write_run_manifest(tmp_path, scan_keys=["scan_1"])

    with caplog.at_level("DEBUG", logger="bloomctl.cyl.ingest"):
        ing.discover_envelopes(tmp_path, pipeline_run_id=None)

    debug_records = [r for r in caplog.records if r.levelname == "DEBUG"]
    assert len(debug_records) == 1
    assert "scan_2" in debug_records[0].message
    assert "scan_3" in debug_records[0].message


@pytest.mark.parametrize(("run_id", "name"), [
    pytest.param(None, "run_manifest.json", id="legacy-no-id"),
    pytest.param("wf-a", "run_manifest.wf-a.json", id="per-run"),
])
def test_discover_envelopes_malformed_run_manifest_json_raises(tmp_path, run_id, name):
    _write_envelope(tmp_path, "scan_1")
    (tmp_path / name).write_text("{ not json", encoding="utf-8")

    with pytest.raises(ing.EnvelopeError) as excinfo:
        ing.discover_envelopes(tmp_path, pipeline_run_id=run_id)

    assert not isinstance(excinfo.value, ing.RunManifestNotFoundError)


@pytest.mark.parametrize(("run_id", "name"), [
    pytest.param(None, "run_manifest.json", id="legacy-no-id"),
    pytest.param("wf-a", "run_manifest.wf-a.json", id="per-run"),
])
def test_discover_envelopes_run_manifest_wrong_schema_raises(tmp_path, run_id, name):
    _write_envelope(tmp_path, "scan_1")
    (tmp_path / name).write_text(json.dumps({"pipeline_run_id": "wf-a"}), encoding="utf-8")

    with pytest.raises(ing.EnvelopeError) as excinfo:
        ing.discover_envelopes(tmp_path, pipeline_run_id=run_id)

    assert not isinstance(excinfo.value, ing.RunManifestNotFoundError)


# Each manifest-failure test runs against the legacy name (no run identity) and the per-run
# name (run identity "wf-a"). The no-id legacy variants are guards: they pass on the pre-#934
# reader too.
_MANIFEST_VARIANTS = [
    pytest.param(None, RUN_MANIFEST_FILENAME, id="legacy-no-id"),
    pytest.param("wf-a", "run_manifest.wf-a.json", id="per-run"),
]


def _fail_opening(monkeypatch, target_name, exc):
    """Make opening exactly `target_name` raise `exc`. `load_run_manifest` reads via
    `Path.open`, so that is what is patched; install it only after the manifest is written,
    since `Path.write_text` goes through `Path.open` too."""
    real_open = Path.open

    def _open(self, *args, **kwargs):
        if self.name == target_name:
            raise exc
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", _open)


@pytest.mark.parametrize(("run_id", "name"), _MANIFEST_VARIANTS)
def test_discover_envelopes_unreadable_run_manifest_raises(tmp_path, monkeypatch, run_id, name):
    _write_envelope(tmp_path, "scan_1")
    _write_run_manifest(tmp_path, scan_keys=["scan_1"], pipeline_run_id=run_id or "wf-test", filename=name)
    _fail_opening(monkeypatch, name, OSError("simulated read error"))

    with pytest.raises(ing.EnvelopeError) as excinfo:
        ing.discover_envelopes(tmp_path, pipeline_run_id=run_id)

    assert not isinstance(excinfo.value, ing.RunManifestNotFoundError)


@pytest.mark.parametrize(("run_id", "name"), [
    pytest.param(None, "run_manifest.json", id="legacy-no-id"),
    pytest.param("wf-a", "run_manifest.wf-a.json", id="per-run"),
])
def test_discover_envelopes_run_manifest_as_directory_raises(tmp_path, run_id, name):
    _write_envelope(tmp_path, "scan_1")
    (tmp_path / name).mkdir()

    with pytest.raises(ing.EnvelopeError) as excinfo:
        ing.discover_envelopes(tmp_path, pipeline_run_id=run_id)

    assert not isinstance(excinfo.value, ing.RunManifestNotFoundError)


def test_discover_envelopes_permission_error_reading_run_manifest_raises(tmp_path, monkeypatch):
    """Review finding: Path.exists()/.is_file() only swallow ENOENT-class errors, not
    EACCES — a pre-check built on those (the original implementation of this fix) would
    let a permission-denied stat escape as a raw, uncaught PermissionError instead of
    failing loud with a readable EnvelopeError. Fixed by reading the manifest directly
    (FileNotFoundError -> absent/unscoped, any other OSError -> EnvelopeError) instead of
    pre-checking with exists()/is_file(). This test pins the observable contract —
    PermissionError specifically, not just a generic OSError stand-in — regardless of
    which internal call raises it."""
    for run_id, name in (("wf-perm", "run_manifest.wf-perm.json"), (None, RUN_MANIFEST_FILENAME)):
        directory = tmp_path / (run_id or "legacy")
        directory.mkdir()
        _write_envelope(directory, "scan_1")
        _write_run_manifest(directory, scan_keys=["scan_1"], pipeline_run_id=run_id or "wf-test", filename=name)
        with monkeypatch.context() as m:
            _fail_opening(m, name, PermissionError("simulated permission error"))
            with pytest.raises(ing.EnvelopeError):
                ing.discover_envelopes(directory, pipeline_run_id=run_id)


# --- batch: per-run manifest resolution (bloom #934) ------------------------


def test_discover_envelopes_per_run_manifest_scopes_discovery(tmp_path):
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1"])

    discovered = ing.discover_envelopes(tmp_path, pipeline_run_id="wf-a")

    assert [p.name for p in discovered.paths] == ["scan_1.result.json"]
    assert discovered.manifest_filename == "run_manifest.wf-a.json"


def test_discover_envelopes_per_run_manifest_wins_over_a_stale_legacy_one(tmp_path):
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1"])
    _write_run_manifest(tmp_path, scan_keys=["scan_1", "scan_2"], pipeline_run_id="wf-old")

    discovered = ing.discover_envelopes(tmp_path, pipeline_run_id="wf-a")

    assert [p.name for p in discovered.paths] == ["scan_1.result.json"]
    assert discovered.missing_scan_keys == []


def test_discover_envelopes_another_runs_per_run_manifest_is_ignored(tmp_path):
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1"])
    _write_per_run_manifest(tmp_path, "wf-b", ["scan_2"])

    discovered = ing.discover_envelopes(tmp_path, pipeline_run_id="wf-a")

    assert [p.name for p in discovered.paths] == ["scan_1.result.json"]


def test_discover_envelopes_legacy_file_naming_another_run_is_no_manifest(tmp_path):
    """With a run identity, this image's writer never writes the legacy name, so a legacy file
    naming a different run is stale or another run's: scoping to it would ingest that run's
    envelopes (bloom #934, PR #940 review)."""
    _write_envelope(tmp_path, "scan_1")
    _write_run_manifest(tmp_path, scan_keys=["scan_1"], pipeline_run_id="wf-old")

    with pytest.raises(ing.RunManifestNotFoundError) as excinfo:
        ing.discover_envelopes(tmp_path, pipeline_run_id="wf-a")

    assert "'wf-a'" in str(excinfo.value) and "'wf-old'" in str(excinfo.value)
    assert RUN_MANIFEST_FILENAME in str(excinfo.value)


def test_discover_envelopes_no_run_id_never_warns_about_the_legacy_manifests_id(tmp_path, caplog):
    """Without a run identity the legacy file is the right name, whatever id it carries."""
    _write_envelope(tmp_path, "scan_1")
    _write_run_manifest(tmp_path, scan_keys=["scan_1"], pipeline_run_id="wf-anything")

    with caplog.at_level("WARNING", logger="bloomctl.cyl.ingest"):
        discovered = ing.discover_envelopes(tmp_path, pipeline_run_id=None)

    assert [p.name for p in discovered.paths] == ["scan_1.result.json"]
    assert [r for r in caplog.records if r.levelname == "WARNING"] == []


def test_discover_envelopes_legacy_fallback_naming_the_same_run_is_quiet(tmp_path, caplog):
    _write_envelope(tmp_path, "scan_1")
    _write_run_manifest(tmp_path, scan_keys=["scan_1"], pipeline_run_id="wf-a")

    with caplog.at_level("WARNING", logger="bloomctl.cyl.ingest"):
        discovered = ing.discover_envelopes(tmp_path, pipeline_run_id="wf-a")

    assert [p.name for p in discovered.paths] == ["scan_1.result.json"]
    assert [r for r in caplog.records if r.levelname == "WARNING"] == []


def test_discover_envelopes_per_run_manifest_naming_another_run_raises(tmp_path):
    _write_envelope(tmp_path, "scan_1")
    _write_run_manifest(
        tmp_path, scan_keys=["scan_1"], pipeline_run_id="wf-b", filename="run_manifest.wf-a.json"
    )

    with pytest.raises(ing.EnvelopeError) as excinfo:
        ing.discover_envelopes(tmp_path, pipeline_run_id="wf-a")

    assert not isinstance(excinfo.value, ing.RunManifestNotFoundError)


def test_discover_envelopes_run_id_with_no_manifest_is_a_distinct_failure(tmp_path):
    _write_envelope(tmp_path, "scan_1")

    with pytest.raises(ing.RunManifestNotFoundError) as excinfo:
        ing.discover_envelopes(tmp_path, pipeline_run_id="wf-a")

    assert isinstance(excinfo.value, ing.EnvelopeError)
    assert "run_manifest.wf-a.json" in str(excinfo.value)
    assert RUN_MANIFEST_FILENAME in str(excinfo.value)


def test_discover_envelopes_invalid_run_id_is_an_envelope_error(tmp_path):
    _write_envelope(tmp_path, "scan_1")

    with pytest.raises(ing.EnvelopeError) as excinfo:
        ing.discover_envelopes(tmp_path, pipeline_run_id="../wf")

    assert not isinstance(excinfo.value, ing.RunManifestNotFoundError)


def test_discover_envelopes_dangling_per_run_symlink_does_not_fall_through(tmp_path):
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")
    _write_run_manifest(tmp_path, scan_keys=["scan_2"], pipeline_run_id="wf-a")
    try:
        (tmp_path / "run_manifest.wf-a.json").symlink_to(tmp_path / "nowhere.json")
    except OSError:
        pytest.skip("symlinks unavailable (Windows without Developer Mode)")

    with pytest.raises(ing.EnvelopeError):
        ing.discover_envelopes(tmp_path, pipeline_run_id="wf-a")


def test_discover_envelopes_no_run_id_ignores_per_run_manifests(tmp_path):
    """(guard: the pre-#934 reader also never looked at per-run names.)"""
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1"])

    discovered = ing.discover_envelopes(tmp_path, pipeline_run_id=None)

    assert [p.name for p in discovered.paths] == ["scan_1.result.json", "scan_2.result.json"]


def test_discover_envelopes_loads_the_manifest_once_with_legacy_allowed(tmp_path, monkeypatch):
    real = ing.load_run_manifest
    calls = []

    def spy(*args, **kwargs):
        calls.append((args, kwargs))
        return real(*args, **kwargs)

    monkeypatch.setattr(ing, "load_run_manifest", spy)
    _write_envelope(tmp_path, "scan_1")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1"])

    ing.discover_envelopes(tmp_path, pipeline_run_id="wf-a")

    assert calls == [((Path(tmp_path), "wf-a"), {"allow_legacy": True})]


def test_discover_envelopes_excluded_file_log_names_the_manifest_read(tmp_path, caplog):
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1"])

    with caplog.at_level("DEBUG", logger="bloomctl.cyl.ingest"):
        ing.discover_envelopes(tmp_path, pipeline_run_id="wf-a")

    debug_records = [r for r in caplog.records if r.levelname == "DEBUG"]
    assert len(debug_records) == 1
    assert "run_manifest.wf-a.json" in debug_records[0].message


def test_ingest_one_envelope_malformed_json_file(tmp_path):
    path = tmp_path / "bad.result.json"
    path.write_text("{ not json", encoding="utf-8")
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "failed"
    assert result.scan_key == "bad"
    assert result.error


def test_ingest_one_envelope_fails_contract_validation(tmp_path):
    env = _envelope_for("scan_bad")
    del env["provenance"]["params"]
    path = tmp_path / "scan_bad.result.json"
    path.write_text(json.dumps(env), encoding="utf-8")
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "failed"
    assert result.scan_key == "scan_bad"


def _skip_contract_validation(monkeypatch):
    """`_envelope_for`'s re-keyed envelopes carry a hand-rolled idempotency_key that (correctly)
    fails sleap-roots-contracts' derived-value check — these tests are about batch mechanics, not
    contract validation (already covered by `test_ingest_one_envelope_fails_contract_validation`
    and the unmodified-fixture blob-upload tests below), so bypass it."""
    monkeypatch.setattr(ing, "validate_envelope", lambda data: None)


def test_ingest_one_envelope_success(monkeypatch, tmp_path):
    _skip_contract_validation(monkeypatch)
    path = _write_envelope(tmp_path, "scan_ok")
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "ok"
    assert result.scan_key == "scan_ok"


def test_ingest_one_envelope_noop_is_skipped(monkeypatch, tmp_path):
    _skip_contract_validation(monkeypatch)
    path = _write_envelope(tmp_path, "scan_dup")
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_NOOP)
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "skipped"


def test_ingest_one_envelope_reports_status_update_mismatch_as_failed(monkeypatch, tmp_path):
    """Review round 4 finding: a delivery that genuinely writes trait/blob data
    (was_noop=False) but whose status UPDATE was silently skipped by the RPC's
    late-delivery-resurrection guard previously reported "ok" with zero signal
    that done_count/failed_count would now permanently disagree with the data
    just written. status_update_matched=False must surface this as a failure."""
    _skip_contract_validation(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-mismatch")
    path = _write_envelope(tmp_path, "scan_mismatch")
    mismatched = {**RESULT_OK, "status_update_matched": False}
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: mismatched)
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "failed"
    assert str(RESULT_OK["source_id"]) in result.error
    assert "not updated" in result.error


def test_ingest_one_envelope_status_mismatch_message_does_not_assume_a_single_cause(
    monkeypatch, tmp_path
):
    """Human PR review finding: status_update_matched=False also occurs when NO row
    ever matched this scan under this workflow at all (e.g. the no-op-path source_id
    gap documented in design.md), not only when a matching row was already 'failed'
    by an earlier reconciliation attempt. The message must not unconditionally assert
    the reconciliation-attempt explanation as if it were the only possibility."""
    _skip_contract_validation(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-mismatch-cause")
    path = _write_envelope(tmp_path, "scan_mismatch_cause")
    mismatched = {**RESULT_OK, "status_update_matched": False}
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: mismatched)
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "failed"
    assert "no row matched" in result.error.lower() or "no matching row" in result.error.lower()


def test_ingest_one_envelope_status_update_matched_true_is_unaffected(monkeypatch, tmp_path):
    _skip_contract_validation(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-ok")
    path = _write_envelope(tmp_path, "scan_ok2")
    matched = {**RESULT_OK, "status_update_matched": True}
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: matched)
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "ok"


def test_ingest_one_envelope_noop_redelivery_under_new_workflow_reports_skipped(
    monkeypatch, tmp_path
):
    """bloom#875's own named test gap ("Any fix should add the Argo shape"): the
    RPC now returns was_noop=True AND status_update_matched=True for a no-op
    re-delivery under a NEW ARGO_WORKFLOW_NAME (fix-cyl-redelivery-status-fallback's
    RPC-side fallback). Pins that this combination -- previously unexercised, since
    RESULT_NOOP never carried status_update_matched and no existing test set
    ARGO_WORKFLOW_NAME on a noop result -- falls through the
    status_update_matched-is-False check (it's True, not False) to the was_noop
    branch and is reported skipped, not failed."""
    _skip_contract_validation(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-new-875")
    path = _write_envelope(tmp_path, "scan_875_noop")
    matched_noop = {**RESULT_NOOP, "status_update_matched": True}
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: matched_noop)
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "skipped"


def test_ingest_one_envelope_status_update_matched_false_ignored_without_workflow_name(
    monkeypatch, tmp_path
):
    """A False (or missing) status_update_matched only matters when a workflow name
    was actually supplied — without one, no status UPDATE was ever attempted, so
    there's nothing to warn about (matches the RPC's own None-when-omitted semantics)."""
    _skip_contract_validation(monkeypatch)
    monkeypatch.delenv("ARGO_WORKFLOW_NAME", raising=False)
    path = _write_envelope(tmp_path, "scan_manual")
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "ok"


def test_ingest_one_envelope_rpc_error_is_mapped(monkeypatch, tmp_path):
    _skip_contract_validation(monkeypatch)
    path = _write_envelope(tmp_path, "scan_err")

    def boom(client, env, **_kw):
        raise _api_error("unresolvable image_ids: matched 1 of 2 to a scan")

    monkeypatch.setattr(ing, "call_insert_envelope", boom)
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "failed"
    assert "cyl_images" in result.error


def test_ingest_one_envelope_isolates_unexpected_error(monkeypatch, tmp_path):
    """A non-APIError exception (e.g. a gotrue auth error or httpx timeout, not just the
    already-handled postgrest.APIError) must be isolated into a failed ScanResult, never
    raised — review finding: this was previously uncaught and would crash the whole batch."""
    _skip_contract_validation(monkeypatch)
    path = _write_envelope(tmp_path, "scan_timeout")

    def boom(client, env, **_kw):
        raise TimeoutError("simulated network timeout")

    monkeypatch.setattr(ing, "call_insert_envelope", boom)
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "failed"
    assert result.scan_key == "scan_timeout"
    assert "simulated network timeout" in result.error


def test_ingest_one_envelope_isolates_unreadable_file_error(tmp_path):
    """load_envelope's Path.read_text can raise UnicodeDecodeError (a ValueError, not
    OSError) on a truncated/corrupt file — e.g. one an OOM-killed producer pod left
    mid-write. Review finding: this propagated past ingest_one_envelope's isolation
    entirely, since the try/except around the load_envelope call only caught
    EnvelopeError, and the broad `except Exception` catch only wrapped the later
    blob/RPC block, not this one — a real file with invalid UTF-8 bytes reproduces it
    without any monkeypatching."""
    path = tmp_path / "scan_corrupt.result.json"
    path.write_bytes(b"\xff\xfe\x00bad-utf8")

    result = ing.ingest_one_envelope(object(), path)

    assert result.status == "failed"
    assert result.scan_key == "scan_corrupt"


def test_batch_ingest_cli_isolates_unreadable_file_among_several(monkeypatch, tmp_path):
    """The same corrupt-file failure, exercised through the full batch command: it must
    be isolated to its own ScanResult, not abort ingestion of the other envelopes. It is a
    retriable failure, so the end-of-batch reconciliation call is deferred to the status
    poller (bloom #1034)."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-corrupt")
    _write_per_run_manifest(tmp_path, 'wf-corrupt', ['scan_1', 'scan_corrupt', 'scan_3'])
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    calls = []
    monkeypatch.setattr(
        ing, "reconcile_unresolved_scans", lambda client, name, **_kw: calls.append(name) or 0
    )
    _write_envelope(tmp_path, "scan_1")
    (tmp_path / "scan_corrupt.result.json").write_bytes(b"\xff\xfe\x00bad-utf8")
    _write_envelope(tmp_path, "scan_3")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code != 0
    payload = {entry["scan_key"]: entry for entry in json.loads(result.stdout)}
    assert payload["scan_1"]["status"] == "ok"
    assert payload["scan_corrupt"]["status"] == "failed"
    assert payload["scan_3"]["status"] == "ok"
    assert calls == [], "a retriable envelope failure defers reconciliation (bloom #1034)"


def test_batch_ingest_cli_isolates_unexpected_network_error_among_several(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)

    def _flaky_call(client, env, **_kw):
        if env["provenance"]["scan_key"] == "scan_2":
            raise TimeoutError("simulated network timeout")
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _flaky_call)
    for key in ("scan_1", "scan_2", "scan_3"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code != 0
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert payload["scan_1"]["status"] == "ok"
    assert payload["scan_2"]["status"] == "failed"
    assert "simulated network timeout" in payload["scan_2"]["error"]
    assert payload["scan_3"]["status"] == "ok"


def test_ingest_one_envelope_sends_envelope_unchanged(monkeypatch, tmp_path):
    _skip_contract_validation(monkeypatch)
    captured = {}
    path = _write_envelope(tmp_path, "scan_ok")

    def cap(client, env, **_kw):
        captured["env"] = env
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", cap)
    ing.ingest_one_envelope(object(), path)
    assert captured["env"]["provenance"]["scan_key"] == "scan_ok"


def test_ingest_one_envelope_predictions_dir_missing_idempotency_key(monkeypatch, tmp_path):
    _skip_contract_validation(monkeypatch)
    env = _envelope_for("scan_noidem")
    del env["provenance"]["idempotency_key"]
    path = tmp_path / "scan_noidem.result.json"
    path.write_text(json.dumps(env), encoding="utf-8")

    result = ing.ingest_one_envelope(object(), path, predictions_dir=tmp_path / "predictions")
    assert result.status == "failed"
    assert "idempotency_key" in result.error


def _nested_predictions_dir(base_dir, scan_key):
    """Copy the flat PREDICTIONS_DIR fixture into base_dir/{scan_key}/ (predict's own nested
    batch-output layout).

    The manifest's `slp_path` entries are rewritten alongside the filenames. They used to be
    left pointing at the original scan_key's filenames, so for any scan_key != SCAN_KEY the
    fixture described files that did not exist — invisible while `build_pending_blobs` never
    touched the disk and the tests stubbed `upload_pending_blobs`.
    """
    import shutil

    nested = base_dir / scan_key
    nested.mkdir(parents=True)
    for f in PREDICTIONS_DIR.iterdir():
        target = nested / f.name.replace(SCAN_KEY, scan_key)
        if f.suffix == ".json":
            target.write_text(
                f.read_text(encoding="utf-8").replace(SCAN_KEY, scan_key), encoding="utf-8"
            )
        else:
            shutil.copy(f, target)
    return base_dir


def test_ingest_one_envelope_predictions_dir_missing_manifest(monkeypatch, tmp_path):
    _skip_contract_validation(monkeypatch)
    path = _write_envelope(tmp_path, "scan_ok")
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    result = ing.ingest_one_envelope(object(), path, predictions_dir=tmp_path / "predictions")
    assert result.status == "failed"


@pytest.mark.parametrize(
    "malicious_scan_key",
    ["../../evil", "..\\..\\evil", "/etc/passwd", "a/../../b"],
)
def test_ingest_one_envelope_rejects_path_traversal_scan_key(
    monkeypatch, tmp_path, malicious_scan_key
):
    """Review finding: provenance.scan_key is producer-supplied JSON content with no
    path-safety constraint from sleap-roots-contracts. Using it as a directory segment
    (predictions_dir / scan_key) must be rejected before any local filesystem access, the
    same way blob_object_path already rejects it for the object-storage key."""
    _skip_contract_validation(monkeypatch)
    env = _envelope_for("scan_ok")
    env["provenance"]["scan_key"] = malicious_scan_key
    path = tmp_path / "scan_ok.result.json"
    path.write_text(json.dumps(env), encoding="utf-8")

    called = {"manifest": False}

    def _boom(*a, **k):
        called["manifest"] = True
        raise AssertionError("must not read any predictions manifest for an unsafe scan_key")

    monkeypatch.setattr(ing, "load_predictions_manifest", _boom)

    result = ing.ingest_one_envelope(
        object(), path, predictions_dir=tmp_path / "predictions"
    )
    assert result.status == "failed"
    assert not called["manifest"]
    assert "scan_key" in result.error


def test_ingest_one_envelope_predictions_dir_uploads_blobs(tmp_path, monkeypatch):
    """Unmodified fixture (real scan_key + real idempotency_key) — exercises the full,
    contract-validated happy path, not just batch mechanics."""
    captured = {}
    path = tmp_path / f"{SCAN_KEY}.result.json"
    path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    predictions_root = tmp_path / "predictions"
    _nested_predictions_dir(predictions_root, SCAN_KEY)

    def cap(client, env, **_kw):
        captured["env"] = env
        return RESULT_OK

    def fake_upload(client, pending, *, scan_key, idempotency_key):
        for p in pending:
            p.blob["s3_location"] = f"s3://x/{p.blob['root_type']}.slp"
        return ing.BlobUploadReport(
            [ing.BlobUploadOutcome(root_type=p.blob["root_type"], ok=True) for p in pending]
        )

    monkeypatch.setattr(ing, "call_insert_envelope", cap)
    monkeypatch.setattr(ing, "upload_pending_blobs", fake_upload)

    result = ing.ingest_one_envelope(object(), path, predictions_dir=predictions_root)
    assert result.status == "ok"
    assert len(captured["env"]["blobs"]) == 2


def test_ingest_one_envelope_predictions_dir_upload_failure(tmp_path, monkeypatch):
    called = {"rpc": False}
    path = tmp_path / f"{SCAN_KEY}.result.json"
    path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    predictions_root = tmp_path / "predictions"
    _nested_predictions_dir(predictions_root, SCAN_KEY)

    def mark_rpc(client, env, **_kw):
        called["rpc"] = True
        return RESULT_OK

    def failing_upload(client, pending, *, scan_key, idempotency_key):
        return ing.BlobUploadReport(
            [ing.BlobUploadOutcome(root_type="primary", ok=False, error="boom")]
        )

    monkeypatch.setattr(ing, "call_insert_envelope", mark_rpc)
    monkeypatch.setattr(ing, "upload_pending_blobs", failing_upload)

    result = ing.ingest_one_envelope(object(), path, predictions_dir=predictions_root)
    assert result.status == "failed"
    assert not called["rpc"]


# --- batch: command wiring -----------------------------------------------------


def _patch_batch_authed(monkeypatch, client=None):
    fake = _RecordingClient() if client is None else client
    monkeypatch.setattr(climod, "_authed_client", lambda profile: fake)
    _skip_contract_validation(monkeypatch)
    return fake


def test_batch_ingest_cli_happy_path(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    for key in ("scan_1", "scan_2", "scan_3"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 0, result.output


# --- fix-cyl-pipeline-run-scan-status: batch reconciliation call -----------


def test_batch_ingest_cli_reconciles_after_all_envelopes_when_workflow_name_set(
    monkeypatch, tmp_path
):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-batch-1")
    _write_per_run_manifest(tmp_path, 'wf-batch-1', ['scan_1', 'scan_2'])
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    calls = []
    monkeypatch.setattr(
        ing, "reconcile_unresolved_scans", lambda client, name, **_kw: calls.append(name) or 0
    )
    for key in ("scan_1", "scan_2"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert calls == ["wf-batch-1"], "must be called exactly once, after every envelope"


def test_batch_ingest_cli_no_reconcile_call_when_workflow_name_unset(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    def boom(client, name, **_kw):
        raise AssertionError("must not be called when ARGO_WORKFLOW_NAME is unset")

    monkeypatch.setattr(ing, "reconcile_unresolved_scans", boom)
    _write_envelope(tmp_path, "scan_1")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 0, result.output


def test_batch_ingest_cli_reconciles_when_no_declared_envelope_was_produced(monkeypatch, tmp_path):
    """The reconciliation call must fire even when there is nothing to ingest —
    every scan under this workflow name failed prediction before producing any
    file at all. Must not be gated on `if discovered.paths: ...`. The run's manifest
    declares a scan whose envelope never appeared."""
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-empty")
    _write_per_run_manifest(tmp_path, "wf-empty", ["scan_1"])
    called = {"auth": False}
    monkeypatch.setattr(
        climod, "_authed_client", lambda p: called.__setitem__("auth", True) or object()
    )
    calls = []
    monkeypatch.setattr(
        ing, "reconcile_unresolved_scans", lambda client, name, **_kw: calls.append(name) or 0
    )
    # no envelope files; the manifest declares scan_1

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 1  # scan_1 is reported missing
    assert called["auth"] is True
    assert calls == ["wf-empty"]


def test_batch_ingest_result_missing_scan_key_alone_still_reconciles_when_workflow_name_set(
    monkeypatch, tmp_path
):
    """Only manifest-declared-missing entries, no files at all — the existing
    'never authenticate' behavior (see the sibling _makes_no_auth_call test)
    is for when ARGO_WORKFLOW_NAME is unset; when it IS set, a client is still
    needed purely to make the one reconciliation call."""
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-missing-only")
    called = {"auth": False}
    monkeypatch.setattr(
        climod, "_authed_client", lambda p: called.__setitem__("auth", True) or object()
    )
    calls = []
    monkeypatch.setattr(
        ing, "reconcile_unresolved_scans", lambda client, name, **_kw: calls.append(name) or 0
    )
    _write_per_run_manifest(tmp_path, "wf-missing-only", ["scan_1", "scan_2"])

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code != 0  # both declared scan_keys are still reported failed
    assert called["auth"] is True
    assert calls == ["wf-missing-only"]


def test_batch_ingest_cli_reconcile_failure_does_not_crash_and_is_reported(monkeypatch, tmp_path):
    """Review finding: the reconciliation call had no exception handling of its own, unlike
    every other RPC call in this file — a transient failure on this one closing call, after
    every real envelope already ingested successfully, crashed the whole command with an
    unhandled traceback instead of the batch's own summary."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-reconcile-boom")
    _write_per_run_manifest(tmp_path, 'wf-reconcile-boom', ['scan_1', 'scan_2'])
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    def boom(client, name, **_kw):
        raise _api_error("simulated transient reconciliation failure")

    monkeypatch.setattr(ing, "reconcile_unresolved_scans", boom)
    for key in ("scan_1", "scan_2"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    # A clean click ctx.exit(1) surfaces as result.exception == SystemExit(1); an unhandled
    # crash (the pre-fix behavior) surfaces as the raw exception itself with no parseable JSON
    # on stdout — assert on the latter, not on `exception is None`, which SystemExit fails too.
    assert isinstance(result.exception, SystemExit), (
        f"must exit cleanly via click, not crash with a raw exception: {result.exception!r}"
    )
    assert result.exit_code != 0
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert payload["scan_1"]["status"] == "ok"
    assert payload["scan_2"]["status"] == "ok"
    reconciliation_entries = [e for e in payload.values() if e["status"] == "failed"]
    assert len(reconciliation_entries) == 1
    assert "simulated transient reconciliation failure" in reconciliation_entries[0]["error"]


def test_batch_ingest_cli_reconcile_permission_error_does_not_name_the_wrong_rpc(
    monkeypatch, tmp_path
):
    """Round 2 /review-pr finding: map_rpc_error's 'permission denied' branch is
    hardcoded to insert_cyl_result_envelope's own grant (bloom_writer/bloom_admin) — but
    the reconciliation call is against fail_cyl_pipeline_run_scans_without_result, which
    is granted to bloom_workflows only, a different role entirely. Reusing that mapper
    here would tell an operator to log in with the wrong account for the wrong RPC."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-perm-denied")
    _write_per_run_manifest(tmp_path, 'wf-perm-denied', ['scan_1'])
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    def boom(client, name, **_kw):
        raise _api_error("permission denied for function fail_cyl_pipeline_run_scans_without_result")

    monkeypatch.setattr(ing, "reconcile_unresolved_scans", boom)
    _write_envelope(tmp_path, "scan_1")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    reconciliation_entries = [e for e in payload.values() if e["status"] == "failed"]
    assert len(reconciliation_entries) == 1
    error = reconciliation_entries[0]["error"]
    assert "insert_cyl_result_envelope" not in error, (
        "must not name the wrong RPC in the hint"
    )
    assert "bloom_writer" not in error and "bloom_admin" not in error, (
        "must not suggest the wrong role — fail_cyl_pipeline_run_scans_without_result "
        "is granted to bloom_workflows only"
    )


def test_batch_ingest_cli_reconcile_permission_error_hints_at_bloom_workflows_role(
    monkeypatch, tmp_path
):
    """Human PR review finding: the reconciliation call authenticates via the same
    client as write-back (`_authed_client(profile)`), which is not guaranteed to
    carry the `bloom_workflows` role that `fail_cyl_pipeline_run_scans_without_result`
    is actually granted to — round 2's fix only stopped the message from naming the
    WRONG role, it never told the operator the RIGHT one to use instead."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-perm-denied-hint")
    _write_per_run_manifest(tmp_path, 'wf-perm-denied-hint', ['scan_1'])
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    def boom(client, name, **_kw):
        raise _api_error(
            "permission denied for function fail_cyl_pipeline_run_scans_without_result"
        )

    monkeypatch.setattr(ing, "reconcile_unresolved_scans", boom)
    _write_envelope(tmp_path, "scan_1")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    reconciliation_entries = [e for e in payload.values() if e["status"] == "failed"]
    assert len(reconciliation_entries) == 1
    assert "bloom_workflows" in reconciliation_entries[0]["error"]


def test_batch_ingest_cli_reconcile_generic_error_has_no_role_hint(monkeypatch, tmp_path):
    """Contrast case: a non-permission error (e.g. a transient network blip) must not
    get the bloom_workflows role hint tacked on — that hint is only accurate/relevant
    for an actual permission-denied response."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-generic-error")
    _write_per_run_manifest(tmp_path, 'wf-generic-error', ['scan_1'])
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    def boom(client, name, **_kw):
        raise _api_error("simulated transient reconciliation failure")

    monkeypatch.setattr(ing, "reconcile_unresolved_scans", boom)
    _write_envelope(tmp_path, "scan_1")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    reconciliation_entries = [e for e in payload.values() if e["status"] == "failed"]
    assert len(reconciliation_entries) == 1
    assert "bloom_workflows" not in reconciliation_entries[0]["error"]


def test_batch_ingest_cli_reconcile_unrelated_permission_denied_gets_no_hint(monkeypatch, tmp_path):
    """Round 7 finding (Behavioral Correctness): the hint's old substring check
    (`"permission denied" in message.lower()`) had no anchor to this specific RPC —
    a message that happens to contain "permission denied" for a completely
    unrelated reason (e.g. a nested error from a different grant inside the
    SECURITY DEFINER body) would get the same misleading bloom_workflows hint
    tacked on. Anchored to the exact RPC name instead."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-unrelated-perm-denied")
    _write_per_run_manifest(tmp_path, 'wf-unrelated-perm-denied', ['scan_1'])
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    def boom(client, name, **_kw):
        raise _api_error("permission denied for relation some_other_unrelated_table")

    monkeypatch.setattr(ing, "reconcile_unresolved_scans", boom)
    _write_envelope(tmp_path, "scan_1")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    reconciliation_entries = [e for e in payload.values() if e["status"] == "failed"]
    assert len(reconciliation_entries) == 1
    assert "bloom_workflows" not in reconciliation_entries[0]["error"], (
        "must not hint at the wrong role for a permission error on something else entirely"
    )


def test_batch_ingest_cli_reconcile_signature_not_found_is_reported_as_expected(
    monkeypatch, tmp_path
):
    """Round 7 finding (Testing Strategy): the poller side (status_poller.py) treats a
    PGRST202 from this same RPC (added by the same migration) as an expected, transient
    deploy-ordering condition, not an alarming failure — but this bloomcli call site had
    no matching framing, reporting a bare, unhinted "function not found" message
    indistinguishable from a real problem. retriable stays True either way (Argo's own
    retryStrategy is the correct recovery mechanism for this transient window), but the
    message should say so is expected rather than reading as a fresh failure."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-pgrst202")
    _write_per_run_manifest(tmp_path, 'wf-pgrst202', ['scan_1'])
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    def boom(client, name, **_kw):
        raise _api_error(
            "Could not find the function public.fail_cyl_pipeline_run_scans_without_result",
            code="PGRST202",
        )

    monkeypatch.setattr(ing, "reconcile_unresolved_scans", boom)
    _write_envelope(tmp_path, "scan_1")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    reconciliation_entries = [e for e in payload.values() if e["status"] == "failed"]
    assert len(reconciliation_entries) == 1
    error = reconciliation_entries[0]["error"].lower()
    assert "expected" in error and ("transient" in error or "deploy" in error)
    assert reconciliation_entries[0]["retriable"] is True


def test_batch_ingest_cli_reconcile_failure_on_a_missing_manifest_is_reported(
    monkeypatch, tmp_path
):
    """Same isolation, exercised through the missing-manifest path (bloom #934): with a run
    identity and no manifest, nothing is ingested, but the reconciliation call still runs,
    and its own failure is reported next to the missing-manifest entry, not raised."""
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-empty-boom")
    monkeypatch.setattr(
        climod, "_authed_client", lambda p: object()
    )

    def boom(client, name, **_kw):
        raise _api_error("simulated transient reconciliation failure")

    monkeypatch.setattr(ing, "reconcile_unresolved_scans", boom)
    # tmp_path is empty: no envelope files, no manifest of either name

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert isinstance(result.exception, SystemExit), (
        f"must exit cleanly via click, not crash with a raw exception: {result.exception!r}"
    )
    assert result.exit_code == 1
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert set(payload) == {"<run-manifest>", "<reconciliation>"}
    assert all(entry["status"] == "failed" for entry in payload.values())
    assert "simulated transient reconciliation failure" in payload["<reconciliation>"]["error"]


def test_batch_ingest_cli_reconcile_success_logs_the_reconciled_count(
    monkeypatch, tmp_path, caplog
):
    """The reconciliation call's return value (how many scans it closed out) was previously
    discarded silently — review finding: no CLI-visible signal that N scans were just marked
    failed by this batch."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-logs-count")
    _write_per_run_manifest(tmp_path, 'wf-logs-count', ['scan_1'])
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    monkeypatch.setattr(ing, "reconcile_unresolved_scans", lambda client, name, **_kw: 3)
    _write_envelope(tmp_path, "scan_1")

    with caplog.at_level("INFO", logger="bloomctl.cyl.ingest"):
        result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 0, result.output
    info_records = [r for r in caplog.records if r.levelname == "INFO"]
    assert any("3" in r.message and "wf-logs-count" in r.message for r in info_records)


def test_batch_ingest_cli_json_all_ok(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    for key in ("scan_1", "scan_2"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert len(payload) == 2
    assert all(entry["status"] == "ok" for entry in payload)


def test_batch_ingest_cli_mixed_statuses_json_output(monkeypatch, tmp_path):
    """Review finding: this scenario (a batch with all three statuses at once — the normal
    case in a real run, not an edge case) had no test on the ingest side, asymmetric with the
    download side's equivalent test."""
    _patch_batch_authed(monkeypatch)

    def _selective_call(client, env, **_kw):
        scan_key = env["provenance"]["scan_key"]
        if scan_key == "scan_2":
            return RESULT_NOOP
        if scan_key == "scan_3":
            raise _api_error("unresolvable image_ids: matched 1 of 2 to a scan")
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _selective_call)
    for key in ("scan_1", "scan_2", "scan_3"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code != 0
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert payload["scan_1"]["status"] == "ok"
    assert payload["scan_2"]["status"] == "skipped"
    assert payload["scan_3"]["status"] == "failed"
    assert "cyl_images" in payload["scan_3"]["error"]


def test_batch_ingest_cli_mixed_statuses_default_output(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)

    def _selective_call(client, env, **_kw):
        scan_key = env["provenance"]["scan_key"]
        if scan_key == "scan_2":
            return RESULT_NOOP
        if scan_key == "scan_3":
            raise _api_error("unresolvable image_ids: matched 1 of 2 to a scan")
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _selective_call)
    for key in ("scan_1", "scan_2", "scan_3"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code != 0
    assert "1 skipped" in result.output.lower()
    assert "1 failed" in result.output.lower()
    assert "scan_3" in result.output


def test_batch_ingest_cli_exits_zero_when_only_failure_is_a_status_update_mismatch(
    monkeypatch, tmp_path
):
    """Review round 5 finding: before this, a batch whose ONLY 'failure' was a
    non-retriable status_update_matched mismatch still exited non-zero — telling
    Argo's retryStrategy to retry a whole write-back pod for something no retry
    could ever fix, eventually failing the entire Workflow (and, via the poller's
    per-workflow-phase rollup, the whole run) over one already-fully-reported scan.
    The batch summary/JSON must still show the real failure — only the exit code
    changes."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-mismatch-only")
    _write_per_run_manifest(tmp_path, 'wf-mismatch-only', ['scan_1', 'scan_mismatch'])

    def _selective_call(client, env, **_kw):
        scan_key = env["provenance"]["scan_key"]
        if scan_key == "scan_mismatch":
            return {**RESULT_OK, "status_update_matched": False}
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _selective_call)
    monkeypatch.setattr(ing, "reconcile_unresolved_scans", lambda client, name, **_kw: 0)
    for key in ("scan_1", "scan_mismatch"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code == 0, result.output
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert payload["scan_mismatch"]["status"] == "failed"
    assert payload["scan_mismatch"]["retriable"] is False
    assert payload["scan_1"]["status"] == "ok"


def test_batch_ingest_cli_exits_nonzero_when_a_genuine_failure_also_present(
    monkeypatch, tmp_path
):
    """A status_update_matched mismatch alongside a GENUINE retriable failure must still
    exit non-zero — the retry might fix the retriable one, even if it can never fix the
    other."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-mixed-mismatch")
    _write_per_run_manifest(tmp_path, 'wf-mixed-mismatch', ['scan_mismatch', 'scan_timeout'])

    def _selective_call(client, env, **_kw):
        scan_key = env["provenance"]["scan_key"]
        if scan_key == "scan_mismatch":
            return {**RESULT_OK, "status_update_matched": False}
        if scan_key == "scan_timeout":
            raise TimeoutError("simulated network timeout")
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _selective_call)
    reconciles = _record_reconcile(monkeypatch)
    for key in ("scan_mismatch", "scan_timeout"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code != 0, result.output
    payload = {entry["scan_key"]: entry for entry in json.loads(result.stdout)}
    assert payload["scan_mismatch"]["retriable"] is False
    assert payload["scan_timeout"]["retriable"] is True
    assert reconciles == [], "the retriable failure defers reconciliation (bloom #1034)"
    assert _deferral_line(1) in result.stderr, "the non-retriable failure is not counted"


def test_batch_ingest_cli_exits_nonzero_when_mismatch_and_reconcile_failure_coexist(
    monkeypatch, tmp_path
):
    """Round 6 /review-pr finding: the two non-.ok-driven exit-code mechanisms (a
    status_update_matched mismatch's retriable=False, and the end-of-batch
    reconciliation call's own isolation) hadn't been exercised together at the CLI
    level — only verified correct by composing two separately-tested units. A
    reconciliation-call failure is a generic/transient RPC error, not provably
    permanent, so it stays retriable=True by default and must still trigger a retry
    even alongside an unrelated, genuinely non-retriable mismatch."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-mismatch-and-reconcile-boom")
    _write_per_run_manifest(tmp_path, 'wf-mismatch-and-reconcile-boom', ['scan_mismatch'])
    monkeypatch.setattr(
        ing, "call_insert_envelope", lambda client, env, **_kw: {**RESULT_OK, "status_update_matched": False}
    )

    def boom(client, name, **_kw):
        raise _api_error("simulated transient reconciliation failure")

    monkeypatch.setattr(ing, "reconcile_unresolved_scans", boom)
    _write_envelope(tmp_path, "scan_mismatch")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code != 0, result.output
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert payload["scan_mismatch"]["retriable"] is False
    reconciliation_entries = [e for e in payload.values() if e["scan_key"] == "<reconciliation>"]
    assert len(reconciliation_entries) == 1
    assert reconciliation_entries[0]["retriable"] is True


def test_batch_ingest_cli_isolates_one_bad_envelope(monkeypatch, tmp_path):
    """Always runs (mocked, no importorskip) — the core isolation guarantee."""
    _patch_batch_authed(monkeypatch)

    def selective_call(client, env, **_kw):
        if env["provenance"]["scan_key"] == "scan_bad":
            raise _api_error("invalid envelope: missing provenance.inputs object")
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", selective_call)

    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_3")
    bad_env = _envelope_for("scan_bad")
    del bad_env["provenance"]["params"]
    (tmp_path / "scan_bad.result.json").write_text(json.dumps(bad_env), encoding="utf-8")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code != 0
    assert "scan_bad" in result.output


def test_batch_ingest_oracle_matches_extract_batch_output_shape(tmp_path, monkeypatch):
    """Manual, dev-machine only — self-skips in CI (verifies discover_envelopes' flat-glob
    assumption against the real extract_batch output shape)."""
    pytest.importorskip("trait_extractor")
    from trait_extractor.extractor import _SIDECAR_SUFFIX  # noqa: F401

    # extract_batch's own output_dir is flat: {scan_key}.result.json directly, no nesting —
    # discover_envelopes' non-recursive glob must match that, not a nested layout.
    _write_envelope(tmp_path, "scan_1")
    discovered = ing.discover_envelopes(tmp_path, pipeline_run_id=None)
    assert len(discovered.paths) == 1
    assert discovered.paths[0].parent == tmp_path


def test_batch_ingest_cli_malformed_envelope_file_is_isolated(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_3")
    (tmp_path / "scan_bad.result.json").write_text("{ not json", encoding="utf-8")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code != 0
    assert "scan_bad" in result.output


def test_batch_ingest_cli_empty_dir_is_noop(monkeypatch, tmp_path):
    called = {"auth": False}
    monkeypatch.setattr(
        climod, "_authed_client", lambda p: called.__setitem__("auth", True) or object()
    )

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert not called["auth"]


def test_batch_ingest_cli_nonexistent_dir_makes_no_call(monkeypatch, tmp_path):
    called = {"auth": False}
    monkeypatch.setattr(
        climod, "_authed_client", lambda p: called.__setitem__("auth", True) or object()
    )

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path / "nope")])

    assert result.exit_code != 0
    assert not called["auth"]


# --- batch: run_manifest.json-scoped discovery wiring (bloom #678) -----------


def test_batch_ingest_result_missing_run_manifest_scan_key_is_reported_failed_json(
    monkeypatch, tmp_path
):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    _write_envelope(tmp_path, "scan_1")
    _write_run_manifest(tmp_path, scan_keys=["scan_1", "scan_9"])

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code != 0
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert payload["scan_1"]["status"] == "ok"
    assert payload["scan_9"]["status"] == "failed"
    assert "scan_9" in payload["scan_9"]["error"]


def test_batch_ingest_result_missing_run_manifest_scan_key_is_reported_failed_default_output(
    monkeypatch, tmp_path
):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    _write_envelope(tmp_path, "scan_1")
    _write_run_manifest(tmp_path, scan_keys=["scan_1", "scan_9"])

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code != 0
    assert "scan_9" in result.output


def test_batch_ingest_cli_malformed_run_manifest_makes_no_auth_call(monkeypatch, tmp_path):
    called = {"auth": False}
    monkeypatch.setattr(
        climod, "_authed_client", lambda p: called.__setitem__("auth", True) or object()
    )
    _write_envelope(tmp_path, "scan_1")
    (tmp_path / RUN_MANIFEST_FILENAME).write_text("{ not json", encoding="utf-8")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code != 0
    assert not called["auth"]


def test_batch_ingest_result_missing_scan_key_alone_makes_no_auth_call(monkeypatch, tmp_path):
    called = {"auth": False}
    monkeypatch.setattr(
        climod, "_authed_client", lambda p: called.__setitem__("auth", True) or object()
    )
    _write_run_manifest(tmp_path, scan_keys=["scan_1", "scan_2"])

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code != 0
    assert not called["auth"]
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert payload["scan_1"]["status"] == "failed"
    assert payload["scan_2"]["status"] == "failed"


def test_batch_ingest_result_mixed_present_and_missing_scan_keys(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    _write_envelope(tmp_path, "scan_1")
    _write_run_manifest(tmp_path, scan_keys=["scan_1", "scan_2"])

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code != 0
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert payload["scan_1"]["status"] == "ok"
    assert payload["scan_2"]["status"] == "failed"


def test_batch_ingest_cli_run_manifest_present_all_scan_keys_ingest_successfully(
    monkeypatch, tmp_path
):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")
    _write_run_manifest(tmp_path, scan_keys=["scan_1", "scan_2"])

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert len(payload) == 2
    assert all(entry["status"] == "ok" for entry in payload)


def test_batch_ingest_result_body_scan_key_mismatch_resolves_to_single_entry(
    monkeypatch, tmp_path
):
    """Review finding: discover_envelopes' missing_scan_keys is filename-derived, while
    ingest_one_envelope relabels by the envelope body's own provenance.scan_key. Without
    reconciliation, the same scan_key could appear twice in one batch with contradictory
    ok/failed statuses, silently shadowing a real successful write-back."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    # File is named scan_A.result.json, but its own body claims scan_key = scan_B.
    mismatched = _envelope_for("scan_B")
    (tmp_path / "scan_A.result.json").write_text(json.dumps(mismatched), encoding="utf-8")
    _write_run_manifest(tmp_path, scan_keys=["scan_A", "scan_B"])

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert len(payload) == 1
    assert payload[0]["scan_key"] == "scan_B"
    assert payload[0]["status"] == "ok"


def test_batch_ingest_result_collision_drop_logs_debug(monkeypatch, tmp_path, caplog):
    """The exclusion path (out-of-scope files) logs at debug level; the collision-drop
    path (a resolved filename/body mismatch) should too, for the same operator-trail
    reason — otherwise the dropped filename disappears from the record entirely."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    mismatched = _envelope_for("scan_B")
    (tmp_path / "scan_A.result.json").write_text(json.dumps(mismatched), encoding="utf-8")
    _write_run_manifest(tmp_path, scan_keys=["scan_A", "scan_B"])

    with caplog.at_level("DEBUG", logger="bloomctl.cyl.ingest"):
        result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code == 0, result.output
    debug_records = [r for r in caplog.records if r.levelname == "DEBUG"]
    assert len(debug_records) == 1
    assert "scan_B" in debug_records[0].message


def test_batch_ingest_result_mismatch_resolved_alongside_a_genuinely_missing_key(
    monkeypatch, tmp_path
):
    """A resolved filename/body mismatch (scan_C, via scan_A.result.json) coexisting with
    a separate, genuinely-missing manifest key (scan_D, no file at all) in the same batch
    — the reconciliation must only drop the collided entry, not the unrelated one."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    mismatched = _envelope_for("scan_C")
    (tmp_path / "scan_A.result.json").write_text(json.dumps(mismatched), encoding="utf-8")
    _write_run_manifest(tmp_path, scan_keys=["scan_A", "scan_C", "scan_D"])

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code != 0
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert payload["scan_C"]["status"] == "ok"
    assert payload["scan_D"]["status"] == "failed"
    assert len(payload) == 2


# --- batch: run identity and the per-run manifest (bloom #934) ---------------


class _Reconciles(list):
    """workflow names reconciled, in order; `.error_messages` holds each call's message."""

    def __init__(self):
        super().__init__()
        self.error_messages = []


def _record_reconcile(monkeypatch):
    calls = _Reconciles()

    def _reconcile(client, name, **kw):
        calls.append(name)
        calls.error_messages.append(kw.get("error_message"))
        return 0

    monkeypatch.setattr(ing, "reconcile_unresolved_scans", _reconcile)
    return calls


class _Inserts(list):
    """scan_keys inserted, in order; `.workflow_names` holds each call's `argo_workflow_name`."""

    def __init__(self):
        super().__init__()
        self.workflow_names = []


def _record_inserts(monkeypatch):
    inserted = _Inserts()

    def _insert(client, env, **kw):
        inserted.append(env["provenance"]["scan_key"])
        inserted.workflow_names.append(kw.get("argo_workflow_name"))
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _insert)
    return inserted


def test_batch_ingest_cli_run_id_with_no_manifest_fails_loud_and_still_reconciles(
    monkeypatch, tmp_path
):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    inserted = _record_inserts(monkeypatch)
    reconciled = _record_reconcile(monkeypatch)
    _write_envelope(tmp_path, "scan_1")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert inserted == [], "an unscoped fallback would ingest every envelope in the shared dir"
    assert reconciled == ["wf-a"]
    # The scans' envelopes may exist, so the durable DB message must not say none was produced.
    message = reconciled.error_messages[0]
    assert "run manifest" in message
    assert "no result produced" not in message
    # An all-fail stage-in leaves no manifest and no envelope (bloom #1000), so the durable
    # message must cover both causes, point at the images-downloader log, and not assert a
    # result may exist or send the operator to re-dispatch a run whose download already failed.
    assert message == ing.NO_RUN_MANIFEST_MESSAGE
    assert "no scan" in message and "staged" in message
    assert "images-downloader" in message
    assert "result may exist" not in message
    assert "re-dispatch" not in message
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    entry = payload["<run-manifest>"]
    assert entry["status"] == "failed"
    assert entry["retriable"] is True
    assert "run_manifest.wf-a.json" in entry["error"]
    assert RUN_MANIFEST_FILENAME in entry["error"]


def test_batch_ingest_cli_legacy_manifest_naming_another_run_fails_loud_and_reconciles(
    monkeypatch, tmp_path
):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    inserted = _record_inserts(monkeypatch)
    reconciled = _record_reconcile(monkeypatch)
    _write_envelope(tmp_path, "scan_1")
    _write_run_manifest(tmp_path, scan_keys=["scan_1"], pipeline_run_id="wf-old")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code == 1
    assert inserted == [], "must not ingest another run's scope"
    assert reconciled == ["wf-a"]
    assert reconciled.error_messages == [ing.NO_RUN_MANIFEST_MESSAGE]
    entry = {e["scan_key"]: e for e in json.loads(result.output)}["<run-manifest>"]
    assert "wf-a" in entry["error"] and "wf-old" in entry["error"]


def test_batch_ingest_cli_normal_reconcile_keeps_the_no_result_message(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    _record_inserts(monkeypatch)
    reconciled = _record_reconcile(monkeypatch)
    _write_envelope(tmp_path, "scan_1")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1"])

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert reconciled == ["wf-a"]
    assert reconciled.error_messages == [None], "the normal path uses the RPC default message"


def test_batch_ingest_cli_run_id_with_no_manifest_default_output_names_it(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    _record_reconcile(monkeypatch)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 1
    assert "run_manifest.wf-a.json" in result.output


def _dangling_symlink(link, target):
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks unavailable (Windows without Developer Mode)")


@pytest.mark.parametrize(
    "setup",
    [
        pytest.param(
            lambda d: (d / "run_manifest.wf-a.json").write_text("{ not json", encoding="utf-8"),
            id="malformed",
        ),
        pytest.param(
            lambda d: _write_run_manifest(
                d, scan_keys=["scan_1"], pipeline_run_id="wf-b", filename="run_manifest.wf-a.json"
            ),
            id="names-another-run",
        ),
        pytest.param(lambda d: (d / "run_manifest.wf-a.json").mkdir(), id="directory"),
        pytest.param(
            lambda d: _dangling_symlink(d / "run_manifest.wf-a.json", d / "nowhere.json"),
            id="dangling-symlink",
        ),
    ],
)
def test_batch_ingest_cli_other_manifest_failures_never_authenticate_or_reconcile(
    monkeypatch, tmp_path, setup
):
    called = {"auth": False}
    monkeypatch.setattr(climod, "_authed_client", lambda p: called.__setitem__("auth", True))
    reconciled = _record_reconcile(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    _write_envelope(tmp_path, "scan_1")
    setup(tmp_path)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert called["auth"] is False
    assert reconciled == []


def test_batch_ingest_cli_permission_error_on_the_manifest_never_reconciles(
    monkeypatch, tmp_path
):
    called = {"auth": False}
    monkeypatch.setattr(climod, "_authed_client", lambda p: called.__setitem__("auth", True))
    reconciled = _record_reconcile(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    _write_envelope(tmp_path, "scan_1")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1"])
    _fail_opening(monkeypatch, "run_manifest.wf-a.json", PermissionError("simulated"))

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 1
    assert called["auth"] is False
    assert reconciled == []


def test_batch_ingest_cli_invalid_run_id_never_authenticates_or_reconciles(
    monkeypatch, tmp_path
):
    called = {"auth": False}
    monkeypatch.setattr(climod, "_authed_client", lambda p: called.__setitem__("auth", True))
    reconciled = _record_reconcile(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "../wf")
    _write_envelope(tmp_path, "scan_1")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "../wf" in result.output
    assert called["auth"] is False
    assert reconciled == []


def test_batch_ingest_cli_padded_run_id_scopes_to_its_per_run_manifest(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", " wf-a\n")
    inserted = _record_inserts(monkeypatch)
    reconciled = _record_reconcile(monkeypatch)
    _write_envelope(tmp_path, "scan_1")
    _write_envelope(tmp_path, "scan_2")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1"])

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert inserted == ["scan_1"]
    # One run identity everywhere: the insert and the reconcile use the stripped value too.
    assert inserted.workflow_names == ["wf-a"]
    assert reconciled == ["wf-a"]


@pytest.mark.parametrize("with_envelopes", [True, False], ids=["envelopes", "empty-dir"])
def test_batch_ingest_cli_blank_run_id_is_no_run_identity(monkeypatch, tmp_path, with_envelopes):
    """A blank value is no run identity: unscoped, no status linkage, no reconciliation call,
    the same as unset (design Decision 3)."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "   ")
    inserted = _record_inserts(monkeypatch)
    reconciled = _record_reconcile(monkeypatch)
    if with_envelopes:
        _write_envelope(tmp_path, "scan_1")
        _write_envelope(tmp_path, "scan_2")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert sorted(inserted) == (["scan_1", "scan_2"] if with_envelopes else [])
    assert inserted.workflow_names == ([None, None] if with_envelopes else [])
    assert reconciled == []


def test_batch_ingest_cli_missing_scan_key_message_names_the_manifest(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    _record_reconcile(monkeypatch)
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_9"])

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code == 1
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert "run_manifest.wf-a.json" in payload["scan_9"]["error"]
    assert payload["scan_9"]["retriable"] is True


def test_batch_ingest_cli_noop_reported_as_skipped(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_NOOP)
    _write_envelope(tmp_path, "scan_1")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload[0]["status"] == "skipped"


def test_batch_ingest_cli_predictions_dir_uploads_blobs(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    def fake_upload(client, pending, *, scan_key, idempotency_key):
        for p in pending:
            p.blob["s3_location"] = f"s3://x/{p.blob['root_type']}.slp"
        return ing.BlobUploadReport(
            [ing.BlobUploadOutcome(root_type=p.blob["root_type"], ok=True) for p in pending]
        )

    monkeypatch.setattr(ing, "upload_pending_blobs", fake_upload)

    envelopes_dir = tmp_path / "envelopes"
    envelopes_dir.mkdir()
    _write_envelope(envelopes_dir, SCAN_KEY)
    predictions_root = tmp_path / "predictions"
    _nested_predictions_dir(predictions_root, SCAN_KEY)

    result = CliRunner().invoke(
        cli,
        [
            "cyl",
            "batch-ingest-result",
            str(envelopes_dir),
            "--predictions-dir",
            str(predictions_root),
        ],
    )

    assert result.exit_code == 0, result.output


def test_batch_ingest_cli_predictions_dir_missing_manifest_isolates_one(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    envelopes_dir = tmp_path / "envelopes"
    envelopes_dir.mkdir()
    _write_envelope(envelopes_dir, "scan_1")
    _write_envelope(envelopes_dir, SCAN_KEY)
    predictions_root = tmp_path / "predictions"
    predictions_root.mkdir()
    # Only SCAN_KEY has a predictions manifest; "scan_1" doesn't.
    _nested_predictions_dir(predictions_root, SCAN_KEY)

    result = CliRunner().invoke(
        cli,
        [
            "cyl",
            "batch-ingest-result",
            str(envelopes_dir),
            "--predictions-dir",
            str(predictions_root),
        ],
    )

    assert result.exit_code != 0
    assert "scan_1" in result.output


def test_batch_ingest_cli_profile_option_passed_through(monkeypatch, tmp_path):
    captured = {}

    def fake_authed_client(profile):
        captured["profile"] = profile
        return object()

    monkeypatch.setattr(climod, "_authed_client", fake_authed_client)
    _skip_contract_validation(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)
    _write_envelope(tmp_path, "scan_1")

    result = CliRunner().invoke(
        cli, ["cyl", "batch-ingest-result", str(tmp_path), "-p", "staging"]
    )

    assert result.exit_code == 0, result.output
    assert captured["profile"] == "staging"


def test_batch_ingest_cli_registration_shows_in_help():
    result = CliRunner().invoke(cli, ["cyl", "--help"])
    assert "batch-ingest-result" in result.output


# --- the idempotency gate (sleap-roots-pipeline #76) -------------------------
#
# predict's .slp output is not byte-reproducible: the same scan, images, models and code SHAs
# yield the SAME idempotency_key but DIFFERENT bytes. The object path embeds that key, so a
# recompute writes different bytes to an occupied address and upload_blob refuses to overwrite.
# The RPC would have made the re-delivery a benign no-op, but the strict upload ran first and
# execution never reached it. These tests pin the gate that fixes the ordering.

IDEM = ENVELOPE["provenance"]["idempotency_key"]


class _PopulatedBucket:
    """Objects already exist at every derived path, holding DIFFERENT bytes.

    The #76 shape: predict recomputed at an unchanged idempotency_key, so the address is the
    same but the bytes are not. `_ExistingBucket` holds only one path; the fixture manifest has
    two artifacts, so a faithful reproduction needs both occupied.
    """

    def __init__(self, object_paths, existing_bytes=b"run A's bytes, not run B's"):
        self.objects = dict.fromkeys(object_paths, existing_bytes)
        self.downloads = []
        self.uploads = []

    def download(self, object_path):
        self.downloads.append(object_path)
        if object_path in self.objects:
            return self.objects[object_path]
        from storage3.exceptions import StorageApiError

        raise StorageApiError("Object not found", "404", 404)

    def upload(self, object_path, data):
        self.uploads.append(object_path)
        self.objects[object_path] = data


def _occupied_paths(scan_key=SCAN_KEY, idem=IDEM):
    return [
        ing.blob_object_path(scan_key, idem, "predictions_slp", rt) for rt in ("primary", "crown")
    ]


def test_source_already_ingested_query_shape_and_true():
    """Pins the literal query. Nothing else can: the fail-open catch turns a typo'd table or
    column name into a silent False, which restores the bug in production with a green suite."""
    client = _RecordingClient(rows=[{"id": 42}])
    gate = ing.source_already_ingested(client, IDEM)
    assert gate.ingested is True
    assert gate.degraded is False
    assert client.queries == [
        {"table": "cyl_trait_sources", "select": "id", "eq": [("idempotency_key", IDEM)], "limit": 1}
    ]


def test_source_already_ingested_empty_list_is_false():
    """postgrest returns [] — never None — for a filter matching nothing. An implementation
    written as `data is not None` would make EVERY first delivery a silent skip: no blobs
    uploaded, no intermediates rows, exit 0 reporting success. Worse than the bug being fixed."""
    client = _RecordingClient(rows=[])
    gate = ing.source_already_ingested(client, IDEM)
    assert gate.ingested is False
    assert gate.degraded is False, "an empty result is a real answer, not a degradation"


@pytest.mark.parametrize(
    "exc",
    [
        # The actual production trigger: a column-permission denial arrives through PostgREST
        # as an APIError carrying 42501. This is the case the migration header, the rollback's
        # safety note and the spec all name, and it was the one with no test.
        _api_error("permission denied for column idempotency_key", code="42501"),
        RuntimeError("boom"),
        AttributeError("'object' object has no attribute 'table'"),
        # A transport fault is NOT an APIError — this is what justifies the broad except, and
        # what goes red if someone narrows it to APIError alone.
        ConnectionError("transport died"),
    ],
)
def test_source_already_ingested_fails_open_and_warns(exc, caplog):
    """Fail open, but never silently: a swallowed 42501 on a column grant is exactly how
    production came to hold zero rows against 84,748 stored videos
    (tests/unit/test_cyl_scan_videos_grants.py). bloomctl configures no logging handler, so the
    warning must be WARNING-level to reach logging.lastResort at all."""
    client = _RecordingClient(raises=exc)
    with caplog.at_level("WARNING"):
        gate = ing.source_already_ingested(client, IDEM)
    assert gate.ingested is False
    assert gate.degraded is True, "a swallowed failure must be reportable, not just logged"
    assert "grant" in gate.degraded_reason.lower()
    assert any(r.levelname == "WARNING" for r in caplog.records)


def test_ingest_one_envelope_skips_upload_when_already_ingested(tmp_path, monkeypatch):
    """The #76 regression. Uses the REAL upload_pending_blobs against a bucket already holding
    divergent bytes -- monkeypatching the upload is what let this bug ship in the first place."""
    captured = {}
    path = tmp_path / f"{SCAN_KEY}.result.json"
    path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    predictions_root = tmp_path / "predictions"
    _nested_predictions_dir(predictions_root, SCAN_KEY)

    bucket = _PopulatedBucket(_occupied_paths())
    client = _RecordingClient(rows=[{"id": 42}], bucket=bucket)

    def cap(client, env, **_kw):
        captured["env"] = env
        return RESULT_NOOP

    monkeypatch.setattr(ing, "call_insert_envelope", cap)

    result = ing.ingest_one_envelope(client, path, predictions_dir=predictions_root)

    assert result.status == "skipped"
    assert bucket.uploads == []
    assert bucket.downloads == []  # the gate short-circuits before upload_blob's existence probe
    assert captured["env"]["blobs"] == []  # original array, unmerged


def test_ingest_one_envelope_still_reads_manifest_when_already_ingested(tmp_path, monkeypatch):
    """The gate deliberately sits AFTER manifest load and blob construction, so every existing
    fail-fast guarantee still applies to a re-delivery. A mutant hoisting it earlier turns this
    green -> red."""
    path = tmp_path / f"{SCAN_KEY}.result.json"
    path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    empty_predictions_root = tmp_path / "predictions"
    (empty_predictions_root / SCAN_KEY).mkdir(parents=True)

    client = _RecordingClient(rows=[{"id": 42}])
    monkeypatch.setattr(
        ing, "call_insert_envelope", lambda *a, **k: pytest.fail("RPC must not be reached")
    )

    result = ing.ingest_one_envelope(client, path, predictions_dir=empty_predictions_root)

    assert result.status == "failed"
    assert "predictions manifest not found" in result.error


def test_cli_skips_upload_when_already_ingested(monkeypatch):
    """Single-envelope command: same gate, and the CLI surface a caller actually sees."""
    bucket = _PopulatedBucket(_occupied_paths())
    client = _RecordingClient(rows=[{"id": 42}], bucket=bucket)
    _patch_authed(monkeypatch, client)
    captured = {}

    def cap(client, env, **_kw):
        captured["env"] = env
        return RESULT_NOOP

    monkeypatch.setattr(ing, "call_insert_envelope", cap)

    res = CliRunner().invoke(
        cli,
        ["cyl", "ingest-result", str(FIXTURE), "--predictions-dir", str(PREDICTIONS_DIR), "--json"],
    )

    assert res.exit_code == 0, res.output
    assert json.loads(res.output)["was_noop"] is True
    assert bucket.uploads == []
    # Pins "SHALL NOT merge the constructed blobs" on THIS path too. Without it, moving the
    # merge outside the gate survives the whole suite -- it was only pinned on the helper path.
    assert captured["env"]["blobs"] == []


def test_no_lookup_when_predictions_dir_is_omitted(monkeypatch):
    """Pass-through mode must not gain a DB round-trip, nor a new fail-open surface."""
    client = _patch_authed(monkeypatch)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda *a, **k: RESULT_OK)

    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])

    assert res.exit_code == 0, res.output
    assert client.queries == []


def test_no_lookup_when_idempotency_key_is_empty(monkeypatch, tmp_path):
    """The empty-key guard must still fire first; `.eq("idempotency_key", "")` could otherwise
    match a legacy row and turn a hard failure into a silent skip."""
    envelope = json.loads(FIXTURE.read_text(encoding="utf-8"))
    envelope["provenance"]["idempotency_key"] = ""
    path = tmp_path / f"{SCAN_KEY}.result.json"
    path.write_text(json.dumps(envelope), encoding="utf-8")

    client = _RecordingClient(rows=[{"id": 42}])
    result = ing.ingest_one_envelope(client, path, predictions_dir=PREDICTIONS_DIR.parent)

    assert result.status == "failed"
    assert "idempotency_key" in result.error
    assert client.queries == []


def test_batch_skips_already_ingested_and_still_uploads_the_new_one(monkeypatch, tmp_path):
    """A mixed batch: the already-ingested envelope must skip its upload without suppressing
    the genuinely-new envelope's."""
    ingested = "idem-scan_done"
    uploaded = []

    def resolver(key):
        return [{"id": 1}] if key == ingested else []

    def fake_upload(client, pending, *, scan_key, idempotency_key):
        uploaded.append(scan_key)
        for p in pending:
            p.blob["s3_location"] = f"s3://x/{p.blob['root_type']}.slp"
        return ing.BlobUploadReport(
            [ing.BlobUploadOutcome(root_type=p.blob["root_type"], ok=True) for p in pending]
        )

    _patch_batch_authed(monkeypatch, _RecordingClient(rows=resolver))
    monkeypatch.setattr(ing, "upload_pending_blobs", fake_upload)
    monkeypatch.setattr(
        ing,
        "call_insert_envelope",
        lambda client, env, **_kw: (
            RESULT_NOOP if env["provenance"]["idempotency_key"] == ingested else RESULT_OK
        ),
    )

    envelopes_dir = tmp_path / "envelopes"
    envelopes_dir.mkdir()
    _write_envelope(envelopes_dir, "scan_done")
    _write_envelope(envelopes_dir, "scan_new")
    predictions_root = tmp_path / "predictions"
    _nested_predictions_dir(predictions_root, "scan_done")
    _nested_predictions_dir(predictions_root, "scan_new")

    result = CliRunner().invoke(
        cli,
        ["cyl", "batch-ingest-result", str(envelopes_dir), "--predictions-dir", str(predictions_root)],
    )

    assert result.exit_code == 0, result.output
    assert uploaded == ["scan_new"]  # the already-ingested scan never reached the upload


def test_batch_check_failure_is_isolated_and_does_not_fail_the_envelope(monkeypatch, tmp_path):
    """Fail-open, per envelope: one lookup raising must not fail that envelope, nor leak into
    the others. The envelope falls through to construct-and-upload exactly as without the gate."""
    uploaded = []

    def resolver(key):
        if key == "idem-scan_broken":
            raise RuntimeError("transport died")
        return []

    def fake_upload(client, pending, *, scan_key, idempotency_key):
        uploaded.append(scan_key)
        for p in pending:
            p.blob["s3_location"] = f"s3://x/{p.blob['root_type']}.slp"
        return ing.BlobUploadReport(
            [ing.BlobUploadOutcome(root_type=p.blob["root_type"], ok=True) for p in pending]
        )

    _patch_batch_authed(monkeypatch, _RecordingClient(rows=resolver))
    monkeypatch.setattr(ing, "upload_pending_blobs", fake_upload)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    envelopes_dir = tmp_path / "envelopes"
    envelopes_dir.mkdir()
    _write_envelope(envelopes_dir, "scan_broken")
    _write_envelope(envelopes_dir, "scan_fine")
    predictions_root = tmp_path / "predictions"
    _nested_predictions_dir(predictions_root, "scan_broken")
    _nested_predictions_dir(predictions_root, "scan_fine")

    result = CliRunner().invoke(
        cli,
        ["cyl", "batch-ingest-result", str(envelopes_dir), "--predictions-dir", str(predictions_root)],
    )

    assert result.exit_code == 0, result.output
    assert sorted(uploaded) == ["scan_broken", "scan_fine"]


def test_a_missing_slp_still_fails_when_already_ingested(tmp_path, monkeypatch):
    """The gate sits after build_pending_blobs precisely so construction-time guarantees keep
    applying to a re-delivery. A missing .slp was claimed as one of them but was not: the only
    existence check lived in verify_blob_checksum, inside the skipped upload. This pins it."""
    path = tmp_path / f"{SCAN_KEY}.result.json"
    path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    predictions_root = tmp_path / "predictions"
    _nested_predictions_dir(predictions_root, SCAN_KEY)
    for slp in (predictions_root / SCAN_KEY).glob("*.slp"):
        slp.unlink()

    client = _RecordingClient(rows=[{"id": 42}])
    monkeypatch.setattr(
        ing, "call_insert_envelope", lambda *a, **k: pytest.fail("RPC must not be reached")
    )

    result = ing.ingest_one_envelope(client, path, predictions_dir=predictions_root)

    assert result.status == "failed"
    assert "blob file not found" in result.error


def test_a_degraded_gate_is_surfaced_on_the_result_not_only_logged(monkeypatch, tmp_path):
    """cyl-batch-ingest-result requires the fail-open to be "surfaced as a warning on that
    envelope's reported result rather than only in a log". The log sink is unreadable in the
    Argo deployment, which is the whole reason the requirement exists — so a logger.warning
    alone does not satisfy it."""

    def resolver(key):
        raise RuntimeError("transport died")

    def fake_upload(client, pending, *, scan_key, idempotency_key):
        for p in pending:
            p.blob["s3_location"] = f"s3://x/{p.blob['root_type']}.slp"
        return ing.BlobUploadReport(
            [ing.BlobUploadOutcome(root_type=p.blob["root_type"], ok=True) for p in pending]
        )

    _patch_batch_authed(monkeypatch, _RecordingClient(rows=resolver))
    monkeypatch.setattr(ing, "upload_pending_blobs", fake_upload)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: RESULT_OK)

    envelopes_dir = tmp_path / "envelopes"
    envelopes_dir.mkdir()
    _write_envelope(envelopes_dir, "scan_degraded")
    predictions_root = tmp_path / "predictions"
    _nested_predictions_dir(predictions_root, "scan_degraded")

    result = CliRunner().invoke(
        cli,
        [
            "cyl",
            "batch-ingest-result",
            str(envelopes_dir),
            "--predictions-dir",
            str(predictions_root),
            "--json",
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload[0]["status"] == "ok"
    assert "idempotency" in payload[0]["warning"].lower()
    assert "grant" in payload[0]["warning"].lower()


def test_cli_fails_open_and_warns_on_stderr_when_the_gate_cannot_answer(monkeypatch):
    """The single-envelope command's "check itself fails" scenario had no command-level test.

    A client with no `.table()` at all is the historical shape (and what a pre-grant deployment
    effectively produces): the gate must fall through to the normal upload path, the envelope
    must not be failed on account of the check, and the degradation must reach stderr —
    bloomctl installs no logging handler, so a logger.warning alone is not visible.
    """
    uploaded = []

    def fake_upload(client, pending, *, scan_key, idempotency_key):
        uploaded.append(scan_key)
        for p in pending:
            p.blob["s3_location"] = f"s3://x/{p.blob['root_type']}.slp"
        return ing.BlobUploadReport(
            [ing.BlobUploadOutcome(root_type=p.blob["root_type"], ok=True) for p in pending]
        )

    _patch_authed_no_db(monkeypatch)
    monkeypatch.setattr(ing, "upload_pending_blobs", fake_upload)
    monkeypatch.setattr(ing, "call_insert_envelope", lambda *a, **k: RESULT_OK)

    res = CliRunner().invoke(
        cli,
        ["cyl", "ingest-result", str(FIXTURE), "--predictions-dir", str(PREDICTIONS_DIR)],
    )

    assert res.exit_code == 0, res.output
    assert uploaded == [SCAN_KEY], "the gate must fall through to the real upload path"
    assert "idempotency-gate check failed" in res.stderr
    assert "grant" in res.stderr.lower()


# --- unmatched no-op (bloom#900 PR B, fix-cyl-noop-redelivery-scan-resolution 7.1-7.5) --------
#
# A no-op re-delivery wrote nothing, so its status_update_matched=False message must not reuse the
# was_noop=False text, which says the delivery's trait/blob data was written. It also must not say
# the row may still be queued: under design D8 the row can already be 'written' with another
# source.

UNMATCHED_NOOP = {**RESULT_NOOP, "status_update_matched": False}
WRITTEN_MISMATCH = {**RESULT_OK, "status_update_matched": False}


def _assert_unmatched_noop_message(message):
    assert f"source_id={RESULT_NOOP['source_id']}" in message
    assert "nothing was written" in message
    assert "not updated" in message
    assert "write-back succeeded" not in message
    assert "trait/blob data" not in message
    assert "queued" not in message


def test_ingest_one_envelope_unmatched_noop_is_a_failure_that_wrote_nothing(
    monkeypatch, tmp_path
):
    _skip_contract_validation(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-unmatched-noop")
    path = _write_envelope(tmp_path, "scan_unmatched_noop")
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: UNMATCHED_NOOP)
    result = ing.ingest_one_envelope(object(), path)
    assert result.status == "failed"
    assert result.retriable is False
    _assert_unmatched_noop_message(result.error)


@pytest.mark.parametrize("as_json", [False, True])
def test_cli_unmatched_noop_reports_already_ingested_then_fails(monkeypatch, as_json):
    _patch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-cli-unmatched-noop")
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: UNMATCHED_NOOP)
    args = ["cyl", "ingest-result", str(FIXTURE)] + (["--json"] if as_json else [])
    res = CliRunner().invoke(cli, args)
    assert res.exit_code != 0
    # The outcome goes to stdout and the failure to stderr, so --json output stays parseable.
    if as_json:
        assert json.loads(res.stdout) == UNMATCHED_NOOP
    else:
        assert "Already ingested (no-op): source_id=55" in res.stdout
    _assert_unmatched_noop_message(res.stderr)


def test_unmatched_noop_without_workflow_name_is_skipped(monkeypatch, tmp_path):
    """No workflow name means no status update was attempted, so a False status_update_matched is
    ignored and the no-op stays benign (the RPC returns NULL there; this pins the guard)."""
    _skip_contract_validation(monkeypatch)
    monkeypatch.delenv("ARGO_WORKFLOW_NAME", raising=False)
    path = _write_envelope(tmp_path, "scan_noop_manual")
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: UNMATCHED_NOOP)
    assert ing.ingest_one_envelope(object(), path).status == "skipped"

    _patch_authed(monkeypatch)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code == 0, res.output
    assert "already ingested" in res.output.lower()


def test_unmatched_noop_and_written_mismatch_messages_differ(monkeypatch, tmp_path):
    assert ing.status_update_matched_message(UNMATCHED_NOOP) != ing.status_update_matched_message(
        WRITTEN_MISMATCH
    )


def test_written_mismatch_message_still_says_data_written(monkeypatch, tmp_path):
    """7.3: the was_noop=False message is unchanged, in the helper and the command."""
    _skip_contract_validation(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-written-mismatch")
    path = _write_envelope(tmp_path, "scan_written_mismatch")
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: WRITTEN_MISMATCH)
    result = ing.ingest_one_envelope(object(), path)
    assert "write-back succeeded" in result.error
    assert "trait/blob data is correct" in result.error

    _patch_authed(monkeypatch)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code != 0
    assert "write-back succeeded" in res.output
    assert "trait/blob data is correct" in res.output


def test_cli_matched_noop_under_workflow_name_exits_zero(monkeypatch):
    _patch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-cli-matched-noop")
    matched_noop = {**RESULT_NOOP, "status_update_matched": True}
    monkeypatch.setattr(ing, "call_insert_envelope", lambda client, env, **_kw: matched_noop)
    res = CliRunner().invoke(cli, ["cyl", "ingest-result", str(FIXTURE)])
    assert res.exit_code == 0, res.output
    assert "already ingested" in res.output.lower()


def test_batch_unmatched_noop_as_the_only_failure_exits_zero(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-batch-unmatched-noop")
    _write_per_run_manifest(tmp_path, "wf-batch-unmatched-noop", ["scan_1", "scan_noop"])

    def _selective_call(client, env, **_kw):
        if env["provenance"]["scan_key"] == "scan_noop":
            return UNMATCHED_NOOP
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _selective_call)
    monkeypatch.setattr(ing, "reconcile_unresolved_scans", lambda client, name, **_kw: 0)
    for key in ("scan_1", "scan_noop"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code == 0, result.output
    payload = {entry["scan_key"]: entry for entry in json.loads(result.output)}
    assert payload["scan_noop"]["status"] == "failed"
    assert payload["scan_noop"]["retriable"] is False
    _assert_unmatched_noop_message(payload["scan_noop"]["error"])
    assert payload["scan_1"]["status"] == "ok"


def test_batch_unmatched_noop_with_a_retriable_failure_exits_nonzero(monkeypatch, tmp_path):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-batch-noop-mixed")
    _write_per_run_manifest(tmp_path, "wf-batch-noop-mixed", ["scan_noop", "scan_timeout"])

    def _selective_call(client, env, **_kw):
        if env["provenance"]["scan_key"] == "scan_noop":
            return UNMATCHED_NOOP
        raise TimeoutError("simulated network timeout")

    monkeypatch.setattr(ing, "call_insert_envelope", _selective_call)
    reconciles = _record_reconcile(monkeypatch)
    for key in ("scan_noop", "scan_timeout"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert result.exit_code != 0, result.output
    payload = {entry["scan_key"]: entry for entry in json.loads(result.stdout)}
    assert payload["scan_noop"]["retriable"] is False
    _assert_unmatched_noop_message(payload["scan_noop"]["error"])
    assert payload["scan_timeout"]["retriable"] is True
    assert reconciles == [], "the retriable failure defers reconciliation (bloom #1034)"
    assert _deferral_line(1) in result.stderr, "the non-retriable failure is not counted"


# --- fix-cyl-writeback-retry-reconcile (bloom #1034): defer reconciliation while a retry can write --
#
# Argo's retryStrategy re-runs the write-back step in the SAME Workflow. Reconciling at the end of
# an attempt that had a retriable envelope failure closed that scan out as 'failed'; the retry then
# ingested it, but insert_cyl_result_envelope's `status != 'failed'` guard kept the row 'failed'.

def _deferral_line(n):
    return ing.RECONCILE_DEFERRED_MESSAGE.format(count=n)


@pytest.mark.parametrize(
    "failure",
    [TimeoutError("simulated network timeout"), _api_error("simulated transient RPC failure")],
    ids=["generic-exception", "rpc-api-error"],
)
def test_batch_ingest_cli_defers_reconcile_when_an_envelope_fails_retriably(
    monkeypatch, tmp_path, failure
):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1", "scan_2"])

    def _call(client, env, **_kw):
        if env["provenance"]["scan_key"] == "scan_2":
            raise failure
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _call)
    reconciles = _record_reconcile(monkeypatch)
    for key in ("scan_1", "scan_2"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert reconciles == [], "a retry could still write scan_2, so nothing may be closed out yet"
    assert result.exit_code == 1, result.output
    payload = {entry["scan_key"]: entry for entry in json.loads(result.stdout)}
    assert "<reconciliation>" not in payload
    assert payload["scan_2"]["status"] == "failed"
    assert payload["scan_2"]["retriable"] is True
    assert _deferral_line(1) in result.stderr


class _RunScanRows:
    """A stateful stand-in for one workflow's cyl_pipeline_run_scans rows plus the two RPCs that
    write them, modelling insert_cyl_result_envelope's `status != 'failed'` guard and
    fail_cyl_pipeline_run_scans_without_result's `'queued'` -> `'failed'` close-out."""

    def __init__(self, scan_keys, *, failing):
        self.status = {key: "queued" for key in scan_keys}
        self.ingested = set()
        self.failing = set(failing)
        self.reconcile_returns = []

    def insert(self, client, env, **_kw):
        key = env["provenance"]["scan_key"]
        if key in self.failing:
            raise TimeoutError("simulated transient failure (rolled back, nothing written)")
        was_noop = key in self.ingested
        self.ingested.add(key)
        if not was_noop and self.status[key] != "failed":
            self.status[key] = "written"
        # The no-op path's primary update matches the row this source already wrote.
        matched = self.status[key] == "written"
        base = RESULT_NOOP if was_noop else RESULT_OK
        return {**base, "status_update_matched": matched}

    def reconcile(self, client, name, **_kw):
        closed = [k for k, s in self.status.items() if s == "queued"]
        for key in closed:
            self.status[key] = "failed"
        self.reconcile_returns.append(len(closed))
        return len(closed)


def test_batch_ingest_cli_retry_after_a_retriable_failure_marks_the_scan_written(
    monkeypatch, tmp_path
):
    """The bloom #1034 regression, end to end across two attempts of the same write-back step.
    scan_3 was dispatched under the workflow but is not in the run manifest (its stage-in failed,
    so write_run_manifest left it out) — the scan only reconciliation can close out."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1", "scan_2"])
    for key in ("scan_1", "scan_2"):
        _write_envelope(tmp_path, key)
    rows = _RunScanRows(["scan_1", "scan_2", "scan_3"], failing=["scan_2"])
    monkeypatch.setattr(ing, "call_insert_envelope", rows.insert)
    monkeypatch.setattr(ing, "reconcile_unresolved_scans", rows.reconcile)

    first = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert rows.status == {"scan_1": "written", "scan_2": "queued", "scan_3": "queued"}
    assert rows.reconcile_returns == []
    assert first.exit_code == 1, first.output

    rows.failing.clear()  # Argo's retry: same files, same workflow name, and scan_2 now succeeds
    second = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    # End state first, so the pre-fix code fails here (scan_2 == 'failed'), not on the exit code.
    assert rows.status == {"scan_1": "written", "scan_2": "written", "scan_3": "failed"}
    assert rows.reconcile_returns == [1]
    payload = {entry["scan_key"]: entry for entry in json.loads(second.stdout)}
    assert payload["scan_1"]["status"] == "skipped"
    assert payload["scan_2"]["status"] == "ok"
    assert second.exit_code == 0, second.output


def test_batch_ingest_cli_missing_declared_and_non_retriable_mismatch_still_reconcile(
    monkeypatch, tmp_path
):
    """Neither a missing manifest-declared file nor a non-retriable mismatch can change on a
    retry, so neither defers reconciliation."""
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1", "scan_9"])
    monkeypatch.setattr(
        ing,
        "call_insert_envelope",
        lambda client, env, **_kw: {**RESULT_OK, "status_update_matched": False},
    )
    reconciles = _record_reconcile(monkeypatch)
    _write_envelope(tmp_path, "scan_1")

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert reconciles == ["wf-a"]
    assert result.exit_code == 1, result.output
    payload = {entry["scan_key"]: entry for entry in json.loads(result.stdout)}
    assert payload["scan_9"]["status"] == "failed"
    assert payload["scan_9"]["retriable"] is True
    assert payload["scan_1"]["retriable"] is False
    assert "<reconciliation>" not in payload
    assert "deferred" not in result.stderr


def test_batch_ingest_cli_missing_declared_scan_key_with_a_retriable_failure_defers(
    monkeypatch, tmp_path
):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1", "scan_2", "scan_9"])

    def _call(client, env, **_kw):
        if env["provenance"]["scan_key"] == "scan_2":
            raise TimeoutError("simulated network timeout")
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _call)
    reconciles = _record_reconcile(monkeypatch)
    for key in ("scan_1", "scan_2"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path), "--json"])

    assert reconciles == []
    assert result.exit_code == 1, result.output
    assert _deferral_line(1) in result.stderr


def test_batch_ingest_cli_deferral_line_counts_every_retriable_envelope_failure(
    monkeypatch, tmp_path
):
    _patch_batch_authed(monkeypatch)
    monkeypatch.setenv("ARGO_WORKFLOW_NAME", "wf-a")
    _write_per_run_manifest(tmp_path, "wf-a", ["scan_1", "scan_2", "scan_3"])

    def _call(client, env, **_kw):
        if env["provenance"]["scan_key"] in ("scan_2", "scan_3"):
            raise TimeoutError("simulated network timeout")
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _call)
    reconciles = _record_reconcile(monkeypatch)
    for key in ("scan_1", "scan_2", "scan_3"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert reconciles == []
    assert _deferral_line(2) in result.stderr
    assert (
        "reconciliation deferred to the status poller: 2 envelope(s) failed retriably"
        in result.stderr
    ), "the literal operators grep write-back pod logs for"
    assert "deferred" not in result.stdout, "the summary on stdout is unchanged"
    assert result.exit_code == 1, result.output


def test_batch_ingest_cli_unset_workflow_name_with_a_retriable_failure_neither_reconciles_nor_defers(
    monkeypatch, tmp_path
):
    """Without a run identity there is no workflow to reconcile, so there is nothing to
    defer either: no RPC call and no deferral line."""
    _patch_batch_authed(monkeypatch)

    def _call(client, env, **_kw):
        if env["provenance"]["scan_key"] == "scan_2":
            raise TimeoutError("simulated network timeout")
        return RESULT_OK

    monkeypatch.setattr(ing, "call_insert_envelope", _call)
    reconciles = _record_reconcile(monkeypatch)
    for key in ("scan_1", "scan_2"):
        _write_envelope(tmp_path, key)

    result = CliRunner().invoke(cli, ["cyl", "batch-ingest-result", str(tmp_path)])

    assert reconciles == []
    assert "deferred" not in result.stderr
    assert result.exit_code == 1, result.output
