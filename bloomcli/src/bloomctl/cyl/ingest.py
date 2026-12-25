"""`bloomctl cyl ingest-result`: read + validate an envelope, call the RPC.

Pure helpers (read/parse, validate, summarize, error-mapping) are separated from
the single Supabase I/O call so the contract is unit-testable without a live
server — mirroring ``download.py``. The command sends the *original* parsed JSON
to ``insert_cyl_result_envelope`` (never a model re-serialization) so the
producer's ``provenance.idempotency_key`` — the RPC's first-writer-wins identity —
is preserved exactly. The RPC's return object and RAISE EXCEPTION messages are
owned by the ``cyl-trait-writeback`` capability; this module only consumes them.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

import click
from sleap_roots_contracts import (
    RunManifestError,
    RunManifestMissingError,
    load_run_manifest,
    pipeline_run_id_from_env,
    run_manifest_filename,
)

from ..credentials import DEFAULT_PROFILE
from ._batch import BatchResult, ScanResult, format_json, format_summary

logger = logging.getLogger(__name__)


class EnvelopeError(Exception):
    """Envelope could not be read or parsed (bad path, non-JSON, empty input)."""


class EnvelopeValidationError(EnvelopeError):
    """Envelope did not conform to the sleap-roots-contracts ResultEnvelope."""


class RunManifestNotFoundError(EnvelopeError):
    """A run identity is set but there is no manifest for this run: neither its per-run
    manifest nor the legacy one exists, or the only file is a legacy one naming a different run
    (bloom #934). Distinct from every other manifest failure because it alone still makes the
    end-of-batch reconciliation call before the batch fails."""


class BlobConstructionError(Exception):
    """A --predictions-dir blob could not be constructed, verified, or uploaded."""


@dataclass
class PendingBlob:
    """One BlobRef-in-progress: its RPC-bound fields (kind/root_type/scan_key/
    checksum/file_size/s3_location/box_link) plus the local .slp path needed to
    verify and upload it. ``s3_location``/``box_link`` start ``None`` and are
    filled in by the upload step."""

    blob: dict[str, Any]
    local_path: Path


def load_envelope(source: str, *, stdin: TextIO | None = None) -> dict[str, Any]:
    """Read and parse a ResultEnvelope from a path, or from stdin when ``source`` is ``-``."""
    if source == "-":
        stream = stdin if stdin is not None else sys.stdin
        text = stream.read()
        where = "stdin"
    else:
        where = repr(source)
        try:
            text = Path(source).read_text(encoding="utf-8")
        except OSError as exc:
            raise EnvelopeError(f"could not read envelope from {where}: {exc}") from exc

    if not text.strip():
        raise EnvelopeError(f"empty envelope input ({where})")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise EnvelopeError(f"envelope from {where} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise EnvelopeError(f"envelope from {where} must be a JSON object")
    return data


@dataclass
class DiscoveredEnvelopes:
    """Result of scoping envelope discovery to the run's manifest, if one resolves (bloom #678,
    #934).

    ``paths``: in-scope ``*.result.json`` files to ingest, sorted. ``missing_scan_keys``:
    manifest-declared scan_keys with no matching file, sorted. ``manifest_filename``: the
    manifest file that scoped discovery, or ``None`` when discovery was unscoped.
    """

    paths: list[Path]
    missing_scan_keys: list[str]
    manifest_filename: str | None = None


def discover_envelopes(
    envelopes_dir: str | Path, *, pipeline_run_id: str | None
) -> DiscoveredEnvelopes:
    """Non-recursive glob for ``*.result.json`` directly under ``envelopes_dir``, sorted,
    scoped to the run's manifest when one resolves.

    Matches the flat layout ``trait_extractor.extractor.extract_batch``'s ``output_dir``
    produces (one ``{scan_key}.result.json`` per scan, no nesting). The manifest is resolved
    by ``sleap_roots_contracts.load_run_manifest`` for ``pipeline_run_id`` (the run identity
    from ``pipeline_run_id_from_env()``, or ``None``):

    - with a run identity: ``run_manifest.<id>.json``, else the legacy ``run_manifest.json``
      only if it names this run (``allow_legacy=True`` during the rollout;
      sleap-roots-pipeline#82 turns it off). With no manifest for this run — neither file, or
      only a legacy one naming a different run — raises ``RunManifestNotFoundError`` rather
      than discovering unscoped over a directory every run shares, or scoping to another run
      (sleap-roots-pipeline#71 design section 2.2).
    - without one: only ``run_manifest.json``; absent means fully unscoped discovery.

    When a manifest resolves, only files whose filename stem is in its ``scan_keys`` are
    returned, and any declared scan_key with no matching file is reported via
    ``DiscoveredEnvelopes.missing_scan_keys``. Raises ``EnvelopeError`` if ``envelopes_dir``
    doesn't exist or isn't a directory, if the resolved manifest is unreadable, not a regular
    file, fails to parse, or names a different run than its per-run file name says, or if the
    contract rejects ``pipeline_run_id`` itself.
    """
    path = Path(envelopes_dir)
    if not path.is_dir():
        raise EnvelopeError(f"envelopes directory does not exist or is not a directory: {path}")

    all_paths = sorted(path.glob("*.result.json"))

    try:
        loaded = load_run_manifest(path, pipeline_run_id, allow_legacy=True)
    except RunManifestMissingError as exc:
        raise RunManifestNotFoundError(str(exc)) from exc
    except (RunManifestError, ValueError, OSError) as exc:
        # The set the contract documents for a consumer that must catch everything, so a new
        # RunManifestError subclass in a later alpha still maps cleanly. load_run_manifest opens
        # rather than probes, so a permission-denied, dangling-symlink or non-file candidate
        # raises here instead of reading as "absent" and falling through to the next name.
        # ValueError covers a malformed manifest (pydantic's ValidationError subclasses it) and a
        # run identity the contract rejects as a file-name component.
        raise EnvelopeError(f"could not read the run manifest in {path}: {exc}") from exc

    if loaded is None:
        return DiscoveredEnvelopes(paths=all_paths, missing_scan_keys=[])

    manifest = loaded.manifest
    manifest_filename = loaded.read.filename
    if (
        pipeline_run_id is not None
        and not loaded.read.is_per_run
        and manifest.pipeline_run_id != pipeline_run_id
    ):
        # With a run identity this image's own writer never writes the legacy name, so a legacy
        # file naming a different run is stale or another run's. Scoping to it would ingest that
        # run's envelopes and mark every real scan of this run failed (PR #940 review).
        raise RunManifestNotFoundError(
            f"no {run_manifest_filename(pipeline_run_id)} in {path.as_posix()}, and "
            f"{manifest_filename} names run {manifest.pipeline_run_id!r}, not this run "
            f"{pipeline_run_id!r}"
        )

    scoped_keys = set(manifest.scan_keys)
    in_scope: list[Path] = []
    excluded: list[str] = []
    seen_keys: set[str] = set()
    for p in all_paths:
        stem = p.name.removesuffix(".result.json")
        if stem in scoped_keys:
            in_scope.append(p)
            seen_keys.add(stem)
        else:
            excluded.append(stem)

    if excluded:
        logger.debug(
            "Excluded %d envelope(s) outside %s scope: %s",
            len(excluded),
            manifest_filename,
            sorted(excluded),
        )

    missing_scan_keys = sorted(scoped_keys - seen_keys)
    return DiscoveredEnvelopes(
        paths=in_scope, missing_scan_keys=missing_scan_keys, manifest_filename=manifest_filename
    )


def validate_envelope(data: dict[str, Any]) -> None:
    """Validate against sleap-roots-contracts as a fail-fast gate (raise on invalid).

    Heavy imports are deferred so ``bloomctl --help`` stays fast. Pydantic's
    ``ValidationError`` is reshaped into a concise :class:`EnvelopeValidationError`
    (never dumped raw) — note the model is *stricter* than the RPC (it requires
    provenance fields the RPC ignores), so this can reject envelopes the RPC would
    otherwise accept, before any network call.
    """
    from pydantic import ValidationError
    from sleap_roots_contracts import ResultEnvelope

    try:
        ResultEnvelope.model_validate(data)
    except ValidationError as exc:
        errors = exc.errors()
        preview = "; ".join(
            f"{'.'.join(str(p) for p in e.get('loc', ()))}: {e.get('msg', '')}".strip(": ")
            for e in errors[:5]
        )
        more = "" if len(errors) <= 5 else f" (+{len(errors) - 5} more)"
        raise EnvelopeValidationError(
            f"envelope failed sleap-roots-contracts validation "
            f"({len(errors)} error(s)): {preview}{more}"
        ) from exc


def load_predictions_manifest(predictions_dir: str | Path, scan_key: str) -> Any:
    """Read ``<predictions_dir>/{scan_key}.predictions.json`` as a ``PredictionManifest``.

    Heavy import deferred so ``bloomctl --help`` stays fast (matches
    ``validate_envelope``'s existing convention).
    """
    from pydantic import ValidationError
    from sleap_roots_contracts import PredictionManifest

    path = Path(predictions_dir) / f"{scan_key}.predictions.json"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise BlobConstructionError(f"predictions manifest not found: {path}") from exc
    try:
        return PredictionManifest.model_validate_json(text)
    except ValidationError as exc:
        raise BlobConstructionError(
            f"predictions manifest at {path} failed validation: {exc}"
        ) from exc
    except ValueError as exc:  # malformed JSON (pydantic wraps json.JSONDecodeError)
        raise BlobConstructionError(f"predictions manifest at {path} is not valid JSON: {exc}") from exc


def build_pending_blobs(
    manifest: Any, predictions_dir: str | Path, existing_blobs: list[dict[str, Any]]
) -> list[PendingBlob]:
    """Build one ``PendingBlob`` per manifest artifact.

    Raises :class:`BlobConstructionError` if ``existing_blobs`` already has an
    entry for a ``(root_type, scan_key)`` a constructed blob would also occupy
    — silently overwriting or duplicating it would hide a real data-integrity
    question (spec: "Conflicting pre-existing blob entry").
    """
    existing_keys = {(b.get("root_type"), b.get("scan_key")) for b in existing_blobs}
    predictions_dir = Path(predictions_dir)
    pending: list[PendingBlob] = []
    for artifact in manifest.artifacts:
        key = (artifact.root_type, manifest.scan_key)
        if key in existing_keys:
            raise BlobConstructionError(
                f"envelope already has a blobs entry for root_type={artifact.root_type!r} "
                f"scan_key={manifest.scan_key!r}, which --predictions-dir would also construct"
            )
        local_path = predictions_dir / artifact.slp_path
        # Defense-in-depth: predict-produced manifests are trusted pipeline
        # output today, but slp_path is still externally-produced structured
        # data flowing into a shared, multi-reader bucket. Refuse anything
        # that would resolve outside predictions_dir (e.g. a corrupted or
        # tampered manifest with a traversal path) before ever reading it.
        resolved_dir = predictions_dir.resolve()
        if not local_path.resolve().is_relative_to(resolved_dir):
            raise BlobConstructionError(
                f"artifact slp_path {artifact.slp_path!r} resolves outside "
                f"predictions_dir ({predictions_dir}) — refusing to read it"
            )
        # Existence is checked HERE, at construction, not only in verify_blob_checksum.
        # verify_blob_checksum runs inside upload_pending_blobs, which the already-ingested
        # gate skips — so without this a re-delivery whose .slp files are missing entirely
        # would be reported as a benign no-op. One stat per artifact buys the guarantee that
        # a manifest naming files that are not there always fails, re-delivery or not.
        if not local_path.is_file():
            raise BlobConstructionError(f"blob file not found: {local_path}")
        blob = {
            "kind": artifact.kind,
            "root_type": artifact.root_type,
            "scan_key": manifest.scan_key,
            "checksum": artifact.checksum,
            "file_size": artifact.file_size,
            "s3_location": None,
            "box_link": None,
        }
        pending.append(PendingBlob(blob=blob, local_path=local_path))
    return pending


def verify_blob_checksum(path: str | Path, expected: str) -> None:
    """Recompute ``path``'s sha256 and compare to ``expected``.

    Raises :class:`BlobConstructionError` if the file is missing, or if the
    checksums disagree (naming the path and both checksums) — predict's
    manifest is an on-disk artifact that could in principle drift from the
    bytes it describes (partial write, manual edit, disk corruption).
    """
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise BlobConstructionError(f"blob file not found: {path}") from exc
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise BlobConstructionError(
            f"checksum mismatch for {path}: expected {expected}, got {actual}"
        )


def blob_object_path(scan_key: str, idempotency_key: str, kind: str, root_type: str) -> str:
    """Deterministic object-storage key for a blob.

    An object-storage key, not a filesystem path — built with a plain string
    join, never ``pathlib.Path`` (which would silently emit backslashes on a
    Windows dev machine and produce a key that doesn't match what a Linux
    CI/prod run would derive for the same inputs). Keyed on ``idempotency_key``
    rather than ``source_id`` (cyl_scan_intermediates's own uniqueness anchor),
    because ``source_id`` is assigned by the RPC and unknown until it responds.
    """
    for name, value in (("scan_key", scan_key), ("idempotency_key", idempotency_key)):
        if "/" in value or "\\" in value or ".." in value:
            raise BlobConstructionError(
                f"{name} {value!r} contains a path separator or '..' — refusing to build "
                "an object-storage key from it"
            )
    return "/".join([scan_key, idempotency_key, f"{kind}.{root_type}.slp"])


@dataclass(frozen=True)
class GateResult:
    """Outcome of the idempotency-gate check.

    ``degraded_reason`` is non-empty when the check could not be answered and the caller fell
    back to the unguarded path. That distinction is load-bearing twice over: it is what the
    batch report surfaces so a missing grant cannot degrade silently, and it is what stops the
    path-collision error from asserting "these bytes belong to no ingested result" when the
    truth is only "we could not find out".
    """

    ingested: bool
    degraded_reason: str = ""

    @property
    def degraded(self) -> bool:
        return bool(self.degraded_reason)


def source_already_ingested(client: Any, idempotency_key: str) -> GateResult:
    """True when ``cyl_trait_sources`` already holds ``idempotency_key``.

    When it does, the RPC's ``ON CONFLICT (idempotency_key) DO NOTHING`` gate will discard this
    delivery's ``blobs`` array without writing it, so uploading those blobs is pointless work
    that can only fail: predict's ``.slp`` output is not byte-reproducible, so a recompute at an
    unchanged key writes *different* bytes to the *same* address and ``upload_blob`` refuses to
    overwrite (sleap-roots-pipeline#76).

    Fails open — every exception yields ``False``, falling through to the existing
    upload-then-RPC path, so behaviour is never worse than without the check. That matters
    because the bloomctl image and the ``SELECT (idempotency_key)`` grant deploy independently;
    a 42501 here simply means the grant has not landed yet. The catch is deliberately broad
    rather than ``APIError``-only: a column-permission denial does arrive as ``APIError``, but a
    transport fault (``httpx.ConnectError``, a read timeout) or an unexpected response body does
    not, and none of them should fail an envelope.

    Failing open *silently* is not acceptable, so this warns. A swallowed 42501 on a column
    grant is precisely how ``_record_video`` left production holding zero rows against 84,748
    stored videos (``tests/unit/test_cyl_scan_videos_grants.py``). ``warning``, not ``debug``:
    bloomctl installs no logging handler, so only WARNING+ reaches ``logging.lastResort``.
    """
    try:
        rows = (
            client.table("cyl_trait_sources")
            .select("id")
            .eq("idempotency_key", idempotency_key)
            .limit(1)
            .execute()
            .data
            # postgrest returns [] (never None) for a filter matching nothing; `or []` keeps a
            # None-ish body from reading as "already ingested", which would silently turn every
            # FIRST delivery into a no-op that uploads nothing and still exits zero.
            or []
        )
    except Exception as exc:  # every failure must fall open; see the docstring
        reason = (
            f"idempotency-gate check failed ({type(exc).__name__}: {exc}); fell back to "
            "upload-then-RPC — the cyl_trait_sources.idempotency_key grant may be missing on "
            "this deployment, in which case re-delivery of a recomputed scan still fails"
        )
        logger.warning("%s", reason)
        return GateResult(ingested=False, degraded_reason=reason)
    # `.data` is a list for every postgrest response shape we expect; anything else is treated
    # as "cannot tell" rather than coerced, because a truthy non-list would read as "ingested"
    # and silently suppress the upload.
    if not isinstance(rows, list):
        reason = f"idempotency-gate check returned an unexpected response shape ({type(rows).__name__})"
        logger.warning("%s", reason)
        return GateResult(ingested=False, degraded_reason=reason)
    return GateResult(ingested=bool(rows))


def upload_blob(
    client: Any, local_path: str | Path, object_path: str, expected_checksum: str
) -> tuple[str, bool]:
    """Upload ``local_path``'s bytes to the ``cyl-intermediates`` bucket at
    ``object_path``, unless an object already exists there.

    Returns ``(location, skipped)``. If an object already exists at
    ``object_path`` with a matching checksum, the upload is skipped
    (idempotent no-op) and ``skipped`` is ``True``. If an object exists there
    with a *different* checksum, raises :class:`BlobConstructionError` rather
    than overwriting it.

    Since ``source_already_ingested`` gates the upload, a divergent-checksum collision is
    reachable in four ways, not one: bytes orphaned by a delivery that died before the RPC;
    bytes orphaned by a *partial* upload (this function's caller records per-blob failures and
    continues); two concurrent deliveries at the same key; and — the likeliest in a deployment
    whose grant has not landed — the gate failing open, in which case the key *is* ingested and
    the bytes *are* referenced. Because the caller cannot tell those apart, nothing is ever
    overwritten, and the raised message states the cause as inference rather than fact.
    """
    from storage3.exceptions import StorageApiError

    bucket = client.storage.from_("cyl-intermediates")
    try:
        existing = bucket.download(object_path)
    except StorageApiError as exc:
        # Only a genuine "not found" means no upload has happened yet. Any
        # other status (permission denied, timeout, 5xx) must propagate --
        # silently treating it as "doesn't exist" would mask a real
        # infra/permission problem as an ordinary first upload.
        if str(getattr(exc, "status", "")) != "404":
            raise
        existing = None

    if existing is not None:
        existing_checksum = hashlib.sha256(existing).hexdigest()
        if existing_checksum == expected_checksum:
            return object_path, True
        raise BlobConstructionError(
            f"object already exists at {object_path} with a different checksum "
            f"(existing={existing_checksum}, new={expected_checksum}) — refusing to overwrite. "
            "Reaching this means the idempotency-gate check reported the key as absent — which "
            "is also what it reports when it could not run at all (it fails open; look for a "
            "preceding WARNING). So these bytes MAY belong to no ingested result — e.g. a "
            "delivery that uploaded then failed before the RPC, whose predictions were later "
            "recomputed — or they may be live bytes a cyl_scan_intermediates row still points "
            "at. Confirm no row references this path before removing anything; deleting a "
            "referenced object leaves that row resolving to a 404. Removal needs DELETE on the "
            "cyl-intermediates bucket (bloom_admin, or an operator via Studio) — bloom_workflows "
            "holds none."
        )

    data = Path(local_path).read_bytes()
    bucket.upload(object_path, data)
    return object_path, False


@dataclass
class BlobUploadOutcome:
    """Outcome of constructing+uploading one blob."""

    root_type: str
    ok: bool
    skipped: bool = False
    location: str = ""
    error: str = ""


@dataclass
class BlobUploadReport:
    """Aggregate outcome of an `upload_pending_blobs` run."""

    outcomes: list[BlobUploadOutcome]

    @property
    def all_ok(self) -> bool:
        return all(o.ok for o in self.outcomes)

    @property
    def failed(self) -> list[BlobUploadOutcome]:
        return [o for o in self.outcomes if not o.ok]


def upload_pending_blobs(
    client: Any, pending: list[PendingBlob], *, scan_key: str, idempotency_key: str
) -> BlobUploadReport:
    """Verify + upload every pending blob, filling in ``s3_location`` on success.

    Each blob is independent: a failure (checksum mismatch, missing file,
    path collision, storage error) is recorded, not raised, so one bad blob
    can't abort the batch — mirroring ``download_images``'s per-frame
    discipline. Whether the *command* proceeds to call the RPC is gated by
    the caller on ``report.all_ok`` (a single-shot RPC call must never see a
    partially-populated ``blobs`` array).
    """
    outcomes: list[BlobUploadOutcome] = []
    for p in pending:
        # root_type is read inside the try (not before it) so a malformed
        # blob dict is recorded as a per-blob failure like everything else,
        # never an uncaught KeyError that kills the whole batch.
        root_type = "<unknown>"
        try:
            root_type = p.blob["root_type"]
            verify_blob_checksum(p.local_path, p.blob["checksum"])
            object_path = blob_object_path(scan_key, idempotency_key, p.blob["kind"], root_type)
            location, skipped = upload_blob(client, p.local_path, object_path, p.blob["checksum"])
            p.blob["s3_location"] = location
            outcomes.append(
                BlobUploadOutcome(root_type=root_type, ok=True, skipped=skipped, location=location)
            )
        except Exception as exc:  # per-blob: record and continue
            outcomes.append(BlobUploadOutcome(root_type=root_type, ok=False, error=str(exc)))
    return BlobUploadReport(outcomes)


def summarize_result(result: dict[str, Any]) -> str:
    """Human-readable one-liner for the RPC's return summary.

    A ``was_noop`` re-delivery is reported as a benign success (the RPC returns a
    null ``scan_id`` on that path, so it is not referenced here).
    """
    source_id = result.get("source_id")
    if result.get("was_noop"):
        return f"Already ingested (no-op): source_id={source_id} — nothing to do."
    return (
        f"Ingested: source_id={source_id} scan_id={result.get('scan_id')} "
        f"traits={result.get('trait_count', 0)} blobs={result.get('blob_count', 0)}."
    )


def status_update_matched_message(result: dict[str, Any]) -> str:
    """The failure message for an RPC result whose ``status_update_matched`` is false.

    The two ``was_noop`` cases differ in what this delivery wrote:

    - ``was_noop`` false: the trait/blob data was written, but no row matched this scan
      under this workflow, or the matching row was already ``'failed'`` (the RPC's
      late-delivery-resurrection guard). Human PR review (design.md's Decision 6
      addendum 7): the message must not assert either cause as the only one.
    - ``was_noop`` true: an already-ingested envelope that wrote nothing. The RPC looks
      for this workflow's row for the source's own recorded scan, or failing that the scan
      of any run-scan row carrying the source (``cyl-trait-writeback``), and finds none to
      update only when neither names a scan, this workflow did not dispatch that scan, its
      row is already ``'failed'``, or its row is already linked to another source
      (fix-cyl-noop-redelivery-scan-resolution, design D3/D8).
      In the last case the row is ``'written'`` and counted done, so the message must not
      say the row may still be waiting.
    """
    source_id = result.get("source_id")
    if result.get("was_noop"):
        return (
            f"already ingested as source_id={source_id}: nothing was written, and this "
            "workflow's cyl_pipeline_run_scans row for that source's scan was not updated. "
            "Either the source's scan could not be resolved, this workflow did not dispatch that "
            "scan, its row was already closed out as 'failed', or its row is already "
            "linked to a different source; verify this scan's row manually."
        )
    return (
        f"write-back succeeded (source_id={source_id}) but this "
        "scan's cyl_pipeline_run_scans status was not updated. Either no row "
        "matched this scan under this workflow, or a matching row was already "
        "closed out as 'failed' by an earlier reconciliation attempt — in the "
        "latter case that outcome is already reflected in the run's failed_count "
        "(not a new failure), but in the former case this scan may still be sitting "
        "as 'queued' with nothing left to resolve it. The written trait/blob data is "
        "correct either way; verify this scan's row manually."
    )


def map_rpc_error(message: str | None, *, profile: str | None = None) -> str:
    """Map an RPC RAISE EXCEPTION message to actionable CLI text.

    Known validations get a hint appended; unrecognized messages are returned
    verbatim (never swallowed). The RAISE strings are owned by the RPC migration
    (``cyl-trait-writeback``) — keep this match table in sync with it.
    """
    msg = (message or "").strip()
    if not msg:
        return "the write-back RPC failed (no message returned)."

    where = f" (profile {profile!r})" if profile else ""

    scan_markers = (
        "no image_ids",
        "unresolvable image_ids",
        "image_ids resolve to",
        "non-numeric image_id",
    )
    if any(m in msg for m in scan_markers):
        return (
            f"{msg}\n"
            f"No matching Bloom scan for this envelope's inputs.image_ids{where}. "
            "The scan's images must already exist in cyl_images on this server — check you are "
            "pointed at the right Bloom and that the images were uploaded."
        )
    if "contract_version mismatch" in msg:
        return (
            f"{msg}\n"
            "This server rejected the envelope's contract_version; re-pin the producer or the "
            "server to a shared contract version."
        )
    if "empty or absent idempotency_key" in msg:
        return (
            f"{msg}\nThe envelope's provenance.idempotency_key is empty — the producer must set it."
        )
    if "disagrees with provenance.scan_key" in msg:
        return (
            f"{msg}\n"
            "The envelope's scan_key is inconsistent — provenance.scan_key must match every "
            "trait/blob scan_key."
        )
    if "missing provenance.scan_key" in msg:
        return f"{msg}\nThe envelope is missing provenance.scan_key."
    if "permission denied" in msg:
        return (
            f"{msg}\n"
            "The authenticated profile lacks EXECUTE on insert_cyl_result_envelope — log in with "
            "a bloom_writer / bloom_admin account."
        )
    # Structural / trait / blob validations and anything unrecognized: verbatim.
    return msg


# --- supabase / storage I/O -------------------------------------------------


def resolve_argo_workflow_name() -> str | None:
    """The run identity: `sleap_roots_contracts.pipeline_run_id_from_env()`, the
    whitespace-stripped `ARGO_WORKFLOW_NAME` (Argo sets it inside the write-back container —
    see sleap-roots-write-back-template.yaml), or None when it is unset or blank (the manual/
    ad-hoc invocation shape). The single definition behind manifest resolution,
    `p_argo_workflow_name` and reconciliation, so they can never target different workflow
    names (bloom #934)."""
    return pipeline_run_id_from_env()


def call_insert_envelope(
    client: Any, envelope: dict[str, Any], *, argo_workflow_name: str | None = None
) -> dict[str, Any]:
    """Call the SECURITY DEFINER RPC with the original envelope; return its jsonb summary.

    `argo_workflow_name`, when given, links the write-back to the matching
    `cyl_pipeline_run_scans` row (fix-cyl-pipeline-run-scan-status) — omitted
    from the payload entirely when None, relying on the RPC's own
    `DEFAULT NULL` rather than sending an explicit null, matching the
    existing manual-invocation call shape exactly.

    Lets ``postgrest.APIError`` propagate so the command can map it to a message.
    """
    payload: dict[str, Any] = {"envelope": envelope}
    if argo_workflow_name is not None:
        payload["p_argo_workflow_name"] = argo_workflow_name
    return client.rpc("insert_cyl_result_envelope", payload).execute().data


# PostgREST's "function signature not found" code — mirrors status_poller.py's
# own `_SIGNATURE_NOT_FOUND_CODE` (both call an RPC from the same migration and
# are exposed to the same deploy-ordering window).
_SIGNATURE_NOT_FOUND_CODE = "PGRST202"
_RECONCILE_RPC_NAME = "fail_cyl_pipeline_run_scans_without_result"


NO_RESULT_MESSAGE = "no result produced for this scan by write-back"
NO_RUN_MANIFEST_MESSAGE = (
    "write-back found no run manifest for this run, so nothing was ingested: either the "
    "images-downloader staged no scan for this run (check its pod log for the download "
    "error), or its manifest did not reach write-back"
)
# scan_key of the synthetic batch entries that report a batch-level failure rather than one
# envelope's: no run manifest for this run, and a failed reconciliation call.
RUN_MANIFEST_SCAN_KEY = "<run-manifest>"
# stderr line when batch-ingest-result leaves its workflow's unresolved scans to the status poller
# (bloom #1034); operators grep write-back pod logs for it.
RECONCILE_DEFERRED_MESSAGE = (
    "reconciliation deferred to the status poller: {count} envelope(s) failed retriably"
)
RECONCILIATION_SCAN_KEY = "<reconciliation>"


def reconcile_unresolved_scans(
    client: Any, argo_workflow_name: str, *, error_message: str = NO_RESULT_MESSAGE
) -> int:
    """Close out, as `'failed'`, any scan dispatched under `argo_workflow_name`
    that write-back never resolved either way — a prediction failure before
    write-back was ever attempted, or an envelope otherwise never produced
    (including the "manifest-declared scan_key with no matching file" case).
    Called at most once, at the end of a batch, only when there is a run identity and no
    envelope the batch attempted failed retriably (bloom #1034: a retry of the write-back
    step could still write that scan, and the RPC's `status != 'failed'` guard would then
    keep a row this call had closed 'failed'; the status poller closes such rows instead).
    `error_message` is recorded on each closed-out row, the only durable record of why;
    the no-run-manifest path passes `NO_RUN_MANIFEST_MESSAGE`, since there the envelopes may
    well exist (bloom #934). Returns the number of scans marked failed."""
    result = (
        client.rpc(
            "fail_cyl_pipeline_run_scans_without_result",
            {
                "p_argo_workflow_name": argo_workflow_name,
                "p_error_message": error_message,
            },
        )
        .execute()
        .data
    )
    return result or 0


def _reconcile_unresolved_scans_result(
    client: Any, argo_workflow_name: str, *, error_message: str | None = None
) -> ScanResult | None:
    """Call `reconcile_unresolved_scans`, isolating any failure instead of raising — matching
    the per-envelope isolation the rest of this file already gives every other RPC call, so a
    transient error on this one closing call can never crash a batch whose every envelope may
    have already ingested successfully (review finding: this call had no isolation of its own).

    Returns `None` on success, after logging how many scans were closed out (previously
    discarded silently). On failure, returns a synthetic `'failed'` `ScanResult` describing it,
    so it surfaces in the batch's own summary/`--json` output and exit code rather than crashing
    the command with an unhandled traceback.
    """
    from postgrest import APIError

    try:
        # Only pass a message when the caller chose one, so the normal path keeps the RPC
        # helper's own default.
        extra = {} if error_message is None else {"error_message": error_message}
        count = reconcile_unresolved_scans(client, argo_workflow_name, **extra)
    except APIError as exc:
        # Deliberately NOT map_rpc_error: that mapper's hints (e.g. "permission
        # denied" -> "log in with a bloom_writer / bloom_admin account") are
        # hardcoded to insert_cyl_result_envelope's own grant, but this call is
        # against fail_cyl_pipeline_run_scans_without_result — granted to
        # bloom_workflows only, a different role entirely (review finding:
        # reusing that mapper here would name the wrong RPC and suggest the
        # wrong role). The raw message is returned verbatim instead, plus a
        # role hint of our own on an actual permission-denied response (human
        # PR review, design.md's Decision 6 addendum 7): this call authenticates
        # via the same client as write-back, which is not guaranteed to carry
        # the bloom_workflows grant this RPC actually requires.
        message = getattr(exc, "message", None) or str(exc)
        if exc.code == _SIGNATURE_NOT_FOUND_CODE:
            # Same expected deploy-ordering window status_poller.py's own
            # reconciliation call already treats quietly (round 7 finding —
            # this bloomcli call site had no matching framing): the migration
            # adding this RPC hasn't applied yet in this environment.
            # retriable stays True (the default) — Argo's own retryStrategy
            # is the correct recovery for this transient window.
            return ScanResult(
                RECONCILIATION_SCAN_KEY,
                "failed",
                f"reconciliation for workflow {argo_workflow_name!r} deferred — RPC "
                "signature not yet migrated (expected, transient deploy-ordering "
                f"window): {message}",
            )
        # Anchored to this specific RPC's exact "permission denied for function
        # <name>" wording (round 7 finding — Behavioral Correctness) rather than
        # a bare "permission denied" substring, which could false-positive on an
        # unrelated permission error that happens to contain the same phrase.
        hint = (
            " — this account must be granted the bloom_workflows role to run "
            "reconciliation (a different grant than write-back's own RPC requires)"
            if f"permission denied for function {_RECONCILE_RPC_NAME}" in message
            else ""
        )
        return ScanResult(
            RECONCILIATION_SCAN_KEY,
            "failed",
            f"failed to reconcile unresolved scans for workflow {argo_workflow_name!r}: "
            f"{message}{hint}",
        )
    except Exception as exc:
        return ScanResult(
            RECONCILIATION_SCAN_KEY,
            "failed",
            f"failed to reconcile unresolved scans for workflow {argo_workflow_name!r}: {exc}",
        )
    if count:
        logger.info(
            "Reconciled %d scan(s) with no write-back result as 'failed' for workflow %s",
            count,
            argo_workflow_name,
        )
    return None


# --- batch: non-raising per-envelope core ------------------------------------


def ingest_one_envelope(
    client: Any,
    envelope_path: str | Path,
    *,
    predictions_dir: str | Path | None = None,
    profile: str | None = None,
) -> ScanResult:
    """Ingest one envelope file, isolating any failure into a `ScanResult` instead of raising.

    Sequences the same steps `ingest_result` (the single-envelope command) does — read/parse via
    the existing `load_envelope` (so an unreadable or malformed file is isolated the same way a
    bad path/stdin input already is for the single command), validate, optionally construct +
    upload blobs (skipped when the key is already ingested), call the RPC — but never
    raises. When `predictions_dir` is given, it is expected
    to be predict's own nested batch output root; this looks up
    `predictions_dir/{scan_key}/{scan_key}.predictions.json` per envelope (reusing
    `load_predictions_manifest`/`build_pending_blobs`/`upload_pending_blobs` unchanged).
    """
    scan_key = envelope_path if isinstance(envelope_path, str) else envelope_path.name
    scan_key = Path(scan_key).name.removesuffix(".result.json")

    try:
        data = load_envelope(str(envelope_path))

        # Prefer the envelope's own provenance.scan_key once it's readable, so a failure after
        # this point is reported under the scan's real key rather than the filename stem.
        scan_key = (data.get("provenance") or {}).get("scan_key") or scan_key

        validate_envelope(data)

        pending: list[PendingBlob] = []
        idempotency_key = ""
        gate_warning = ""
        if predictions_dir is not None:
            idempotency_key = data["provenance"].get("idempotency_key") or ""
            if not idempotency_key:
                return ScanResult(
                    scan_key,
                    "failed",
                    "envelope's provenance.idempotency_key is empty or absent — required to "
                    "derive the cyl-intermediates object path; the producer must set it before "
                    "blobs can be uploaded",
                )
            # scan_key is producer-supplied JSON content (no path-safety constraint from
            # sleap-roots-contracts) and is about to become a directory *segment*, not just a
            # string embedded in a filename — reject the same unsafe characters
            # blob_object_path already rejects for the object-storage key, before any local
            # filesystem access (review finding: this was a path-traversal gap).
            if "/" in scan_key or "\\" in scan_key or ".." in scan_key:
                return ScanResult(
                    scan_key,
                    "failed",
                    f"provenance.scan_key {scan_key!r} contains a path separator or '..' — "
                    "refusing to build a local predictions-dir path from it",
                )
            scan_predictions_dir = Path(predictions_dir) / scan_key
            try:
                manifest = load_predictions_manifest(scan_predictions_dir, scan_key)
                pending = build_pending_blobs(
                    manifest, scan_predictions_dir, data.get("blobs") or []
                )
            except BlobConstructionError as exc:
                return ScanResult(scan_key, "failed", str(exc))

            # The idempotency gate, deliberately HERE: after manifest load and
            # build_pending_blobs (so a missing/malformed manifest, a missing .slp, an
            # slp_path escaping predictions_dir, and a conflicting pre-existing blobs entry
            # all still fail fast on a re-delivery exactly as on a first delivery) and before
            # any bucket access. An already-ingested key means the RPC will discard this
            # envelope's blobs anyway, so uploading them is work that can only fail once
            # predict has recomputed them (sleap-roots-pipeline#76).
            gate = source_already_ingested(client, idempotency_key)
            gate_warning = gate.degraded_reason
            if not gate.ingested:
                report = upload_pending_blobs(
                    client, pending, scan_key=scan_key, idempotency_key=idempotency_key
                )
                if not report.all_ok:
                    details = "; ".join(f"{o.root_type}: {o.error}" for o in report.failed)
                    return ScanResult(
                        scan_key,
                        "failed",
                        f"blob upload failed for {len(report.failed)} of {len(report.outcomes)} "
                        f"blob(s): {details}",
                    )
                data["blobs"] = [*(data.get("blobs") or []), *(p.blob for p in pending)]

        from postgrest import APIError

        argo_workflow_name = resolve_argo_workflow_name()
        try:
            result = call_insert_envelope(
                client, data, argo_workflow_name=argo_workflow_name
            )
        except APIError as exc:
            return ScanResult(
                scan_key,
                "failed",
                map_rpc_error(getattr(exc, "message", None), profile=profile),
            )

        if not isinstance(result, dict):
            return ScanResult(scan_key, "failed", f"unexpected RPC response shape: {result!r}")

        # Found during /review-pr round 4: status_update_matched=False means the RPC
        # updated no cyl_pipeline_run_scans row of this workflow for this delivery, so
        # done_count/failed_count can disagree with what this delivery saw; reporting it
        # "ok" or "skipped" would hide that. status_update_matched_message gives the
        # possible causes, which differ with was_noop. status_update_matched is None when
        # argo_workflow_name wasn't supplied (no update was attempted — the existing
        # manual/ad-hoc shape, unaffected).
        #
        # retriable=False (found during /review-pr round 5): every cause is permanent for
        # this delivery — a retry sends the same envelope against the same rows and gets the
        # same answer. Without this, batch_ingest_result's exit code alone was
        # indistinguishable from a genuinely retriable failure, so an Argo-retried write-back
        # pod would burn its whole retry budget on something no retry could fix, ultimately
        # failing the entire Workflow — and with it, every other scan in the same batch that
        # actually succeeded.
        if argo_workflow_name is not None and result.get("status_update_matched") is False:
            return ScanResult(
                scan_key,
                "failed",
                status_update_matched_message(result),
                retriable=False,
            )

        if result.get("was_noop"):
            return ScanResult(scan_key, "skipped", warning=gate_warning)
        return ScanResult(scan_key, "ok", warning=gate_warning)
    except Exception as exc:  # batch isolation: any failure at any stage (an unreadable/corrupt
        # file, a contract-validation error, a blob problem, a transient network/auth error) must
        # never abort the rest of the batch. Deliberately covers the whole read->validate->blob->RPC
        # pipeline in one block, not just the RPC call — review finding: load_envelope's
        # Path.read_text can raise UnicodeDecodeError (a ValueError, not the OSError load_envelope
        # itself catches), which previously escaped this function entirely since the narrower
        # try/except around load_envelope only caught EnvelopeError.
        return ScanResult(scan_key, "failed", str(exc))


# --- command ----------------------------------------------------------------


@click.command(name="ingest-result")
@click.argument("envelope")
@click.option(
    "-p",
    "--profile",
    default=DEFAULT_PROFILE,
    show_default=True,
    help="Credentials profile to use (must have write access to the RPC).",
)
@click.option(
    "--json",
    "as_json",
    is_flag=True,
    help="Emit the RPC result object as JSON on stdout (e.g. to capture source_id).",
)
@click.option(
    "--predictions-dir",
    "predictions_dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=None,
    help=(
        "Directory containing predict's {scan_key}.predictions.json + .slp files. "
        "When given, constructs BlobRef entries from the manifest, uploads the .slp "
        "bytes to the cyl-intermediates bucket, and merges them into the envelope's "
        "blobs before ingesting — unless the envelope was already ingested, in which "
        "case the upload is skipped (the RPC discards those blobs anyway). Omit to "
        "forward blobs unchanged (no upload)."
    ),
)
def ingest_result(
    envelope: str, profile: str, as_json: bool, predictions_dir: Path | None
) -> None:
    """Ingest a per-scan ResultEnvelope (a path, or - for stdin) into Bloom.

    Validates the envelope against sleap-roots-contracts, then calls the
    insert_cyl_result_envelope RPC. Re-ingesting an already-ingested envelope is a
    benign no-op (first-writer-wins), reported distinctly from a real error.
    """
    from ..cli import _authed_client

    # Read + validate before any network call: the model gate catches shape and
    # missing-provenance errors up front (fails fast without authenticating). Some
    # value-level checks (e.g. an empty idempotency_key) are enforced only by the
    # RPC and surface below.
    try:
        data = load_envelope(envelope)
        validate_envelope(data)
    except EnvelopeError as exc:
        raise click.ClickException(str(exc)) from exc

    # Blob construction is pure (no I/O beyond local files) so it stays before
    # authentication, matching the envelope gate's "fail fast before any
    # network call" discipline. Upload needs the authed client, so it happens
    # after — but before the RPC call, since a single-shot RPC must never see
    # a partially-populated blobs array. The idempotency gate lives with the upload
    # for the same reason: it needs the client, and hoisting it up here would drag
    # authentication ahead of construction and void this very property.
    pending: list[PendingBlob] = []
    if predictions_dir is not None:
        # scan_key has no contract-level default (Provenance requires it), so
        # validate_envelope already guarantees it's present; idempotency_key
        # DOES default to "" in the contract (a producer convenience -- the
        # model derives it from other fields when blank), so a validated
        # envelope's raw JSON can genuinely omit it. The RPC already rejects
        # that case cleanly ("empty or absent idempotency_key"); check it here
        # too, before spending time uploading blobs for a scheme (Decision 5)
        # that requires a real key to be correct.
        scan_key = data["provenance"]["scan_key"]
        idempotency_key = data["provenance"].get("idempotency_key") or ""
        if not idempotency_key:
            raise click.ClickException(
                "envelope's provenance.idempotency_key is empty or absent — required to "
                "derive the cyl-intermediates object path (see design.md Decision 5); the "
                "producer must set it before blobs can be uploaded"
            )
        try:
            manifest = load_predictions_manifest(predictions_dir, scan_key)
            pending = build_pending_blobs(manifest, predictions_dir, data.get("blobs") or [])
        except BlobConstructionError as exc:
            raise click.ClickException(str(exc)) from exc

    client = _authed_client(profile)

    # The gate sits here, after _authed_client, rather than beside the manifest read above:
    # it needs the client, and putting it earlier would force authentication ahead of blob
    # construction, inverting the fail-fast-before-any-network-call discipline the comment
    # above records. See ingest_one_envelope for why "after construction" is also the right
    # place on its own merits.
    gate = (
        source_already_ingested(client, idempotency_key)
        if predictions_dir is not None
        else GateResult(ingested=False)
    )
    if gate.degraded:
        # stderr, not the logger: bloomctl installs no handler, so a logger.warning reaches
        # only logging.lastResort with no formatter. The batch path surfaces this on the
        # per-scan result instead; this command has no such envelope to hang it on.
        click.echo(f"WARNING: {gate.degraded_reason}", err=True)
    if predictions_dir is not None and not gate.ingested:
        report = upload_pending_blobs(
            client, pending, scan_key=scan_key, idempotency_key=idempotency_key
        )
        if not report.all_ok:
            details = "; ".join(f"{o.root_type}: {o.error}" for o in report.failed)
            raise click.ClickException(
                f"blob upload failed for {len(report.failed)} of {len(report.outcomes)} "
                f"blob(s): {details}"
            )
        data["blobs"] = [*(data.get("blobs") or []), *(p.blob for p in pending)]

    from postgrest import APIError

    argo_workflow_name = resolve_argo_workflow_name()
    try:
        result = call_insert_envelope(
            client, data, argo_workflow_name=argo_workflow_name
        )
    except APIError as exc:
        raise click.ClickException(
            map_rpc_error(getattr(exc, "message", None), profile=profile)
        ) from exc

    # The RPC RETURNS jsonb (an object) on every path; guard so any future
    # shape change surfaces as a clean error, not a bare AttributeError.
    if not isinstance(result, dict):
        raise click.ClickException(f"unexpected RPC response shape: {result!r}")

    if as_json:
        click.echo(json.dumps(result))
    else:
        click.echo(summarize_result(result))

    # See ingest_one_envelope's identical check for why this matters (review
    # round 4): this workflow's run-scan row was not updated. Checked after
    # printing the result, so the operator sees both the real outcome (written,
    # or "Already ingested (no-op)") and the failure, then the command still
    # exits non-zero — unlike batch_ingest_result's own retriable=False handling
    # (review round 5), a non-zero exit here has no automated-retry consequence
    # to worry about: this command is the manual/ad-hoc invocation shape, run by
    # a human who sees the failure directly, not a write-back pod Argo will retry.
    if argo_workflow_name is not None and result.get("status_update_matched") is False:
        raise click.ClickException(status_update_matched_message(result))


# --- batch: command -----------------------------------------------------------


@click.command(name="batch-ingest-result")
@click.argument("envelopes_dir", type=click.Path(file_okay=False, path_type=Path))
@click.option(
    "-p",
    "--profile",
    default=DEFAULT_PROFILE,
    show_default=True,
    help="Credentials profile to use (must have write access to the RPC).",
)
@click.option(
    "--json",
    "as_json",
    is_flag=True,
    help="Emit the batch result as a JSON array on stdout.",
)
@click.option(
    "--predictions-dir",
    "predictions_dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=None,
    help=(
        "Predict's own nested batch output root, containing "
        "{scan_key}/{scan_key}.predictions.json + .slp files per scan. When given, constructs + "
        "uploads blobs for each envelope from its own scan_key's subdirectory — except for an "
        "envelope already ingested, whose upload is skipped (the RPC discards those blobs "
        "anyway). Omit to forward blobs unchanged (no upload)."
    ),
)
@click.pass_context
def batch_ingest_result(
    ctx: click.Context,
    envelopes_dir: Path,
    profile: str,
    as_json: bool,
    predictions_dir: Path | None,
) -> None:
    """Ingest every {scan_key}.result.json file directly under ENVELOPES_DIR — the batch
    sibling of `ingest-result`. With ARGO_WORKFLOW_NAME set (whitespace stripped), only the
    files listed in the run's manifest (run_manifest.<ARGO_WORKFLOW_NAME>.json, else a
    run_manifest.json that names this run) are ingested; with no manifest for this run nothing
    is ingested, and the batch fails after closing out the workflow's unresolved scans.
    Without it (unset or blank), run_manifest.json scopes the batch when present, and every
    file is ingested when it is not. A declared scan_key with no matching
    file is reported as a failure — unless a differently-named file's own content actually
    reports that scan_key (a filename/body mismatch), in which case the real outcome wins and
    the failure is dropped. Isolates per-envelope failures (one bad envelope doesn't abort the
    batch); exits non-zero if any failure is retriable. An envelope that failed retriably leaves
    the workflow's unresolved scans to the status poller instead of closing them out here."""
    argo_workflow_name = resolve_argo_workflow_name()

    manifest_results: list[ScanResult] = []
    reconcile_message: str | None = None
    retriable_envelope_failures = 0
    try:
        discovered = discover_envelopes(envelopes_dir, pipeline_run_id=argo_workflow_name)
    except RunManifestNotFoundError as exc:
        # The run knows its identity but has no manifest of its own, so no scope exists.
        # Ingesting every envelope in a directory every run shares — or another run's scope —
        # would silently widen it (bloom #934). Ingest nothing, but still close out this
        # workflow's scans through the normal path below. The entry is retriable so write-back,
        # and with it the Workflow, ends Failed; a retry repeats the same idempotent outcome.
        discovered = DiscoveredEnvelopes(paths=[], missing_scan_keys=[])
        manifest_results = [
            ScanResult(RUN_MANIFEST_SCAN_KEY, "failed", f"{exc}; nothing was ingested")
        ]
        reconcile_message = NO_RUN_MANIFEST_MESSAGE
    except EnvelopeError as exc:
        raise click.ClickException(str(exc)) from exc

    missing_results = manifest_results + [
        ScanResult(
            key,
            "failed",
            f"{discovered.manifest_filename} lists scan_key {key!r} but no {key}.result.json "
            f"was found in {envelopes_dir}",
        )
        for key in discovered.missing_scan_keys
    ]

    if not discovered.paths and not missing_results:
        # Reachable only without a run identity (bloom #934): with one, a resolved manifest
        # declares at least one scan_key, and no manifest for this run is the
        # RunManifestNotFoundError path above. So this is the manual/local
        # no-envelopes-no-manifest shape: no client, no RPC call.
        click.echo("No envelope files found; nothing to ingest.")
        return

    if discovered.paths:
        from ..cli import _authed_client

        client = _authed_client(profile)
        ingest_results = [
            ingest_one_envelope(client, path, predictions_dir=predictions_dir, profile=profile)
            for path in discovered.paths
        ]
        # ingest_one_envelope relabels its result by the envelope body's own scan_key once
        # read, which can differ from the filename discover_envelopes matched against the
        # manifest. Drop a "missing" entry for any key that was, in fact, actually ingested —
        # otherwise the same scan_key could appear twice with contradictory ok/failed statuses.
        ingested_scan_keys = {r.scan_key for r in ingest_results}
        collided_keys = sorted(
            r.scan_key for r in missing_results if r.scan_key in ingested_scan_keys
        )
        if collided_keys:
            logger.debug(
                "Dropped %d manifest-declared-missing entry/entries superseded by an "
                "actual ingest result under the same scan_key (filename/body scan_key "
                "mismatch): %s",
                len(collided_keys),
                collided_keys,
            )
        missing_results = [r for r in missing_results if r.scan_key not in ingested_scan_keys]
        scan_results = ingest_results + missing_results
        retriable_envelope_failures = sum(
            1 for r in ingest_results if r.status == "failed" and r.retriable
        )
    else:
        # Only manifest-declared-missing entries, no files at all. The
        # pre-existing "never authenticate" behavior is preserved when
        # ARGO_WORKFLOW_NAME is unset; when it IS set, a client is needed
        # purely to make the one reconciliation call below.
        if argo_workflow_name:
            from ..cli import _authed_client

            client = _authed_client(profile)
        scan_results = missing_results

    # bloom #1034: Argo retries this step in the same Workflow, against the same rows. Closing
    # out this workflow's 'queued' rows while an envelope failed retriably would mark 'failed' a
    # scan the retry may then ingest — and insert_cyl_result_envelope's `status != 'failed'`
    # guard would keep it 'failed' despite its data being written. The rule is conservative:
    # any attempted envelope flagged retriable defers, including permanent errors such as a
    # truncated file or a contract-validation failure, because `retriable` defaults to True.
    # Missing declared files, a missing run manifest and non-retriable failures don't defer:
    # they are not attempted envelopes, and their files come from earlier DAG steps a step retry
    # does not re-run. status_poller.py closes deferred rows once this workflow can write
    # nothing more. stderr, because bloomctl installs no logging handler and an INFO log never
    # reaches the Argo pod log.
    if argo_workflow_name and retriable_envelope_failures:
        click.echo(
            RECONCILE_DEFERRED_MESSAGE.format(count=retriable_envelope_failures), err=True
        )
    elif argo_workflow_name:
        reconcile_failure = _reconcile_unresolved_scans_result(
            client, argo_workflow_name, error_message=reconcile_message
        )
        if reconcile_failure is not None:
            scan_results = [*scan_results, reconcile_failure]

    batch_result = BatchResult(scan_results)

    if as_json:
        click.echo(format_json(batch_result))
    else:
        click.echo(
            format_summary(
                batch_result, verb="Ingested", noun="envelope", destination=str(envelopes_dir)
            )
        )

    # needs_retry, not .ok: a batch whose only failures are non-retriable
    # status_update_matched mismatches (a written delivery or an
    # already-ingested no-op whose run-scan row the RPC did not update; a retry
    # sends the same envelope and gets the same answer) still shows up as failed in the summary/JSON
    # above — .ok correctly stays False, and any human/script reading that output
    # sees it — but exiting non-zero here would tell Argo's retryStrategy to
    # retry the whole write-back pod, which can never change this outcome and
    # would burn the retry budget until the run's own Argo Workflow phase itself
    # fails, cascading one already-fully-reported, unfixable scan into the
    # entire run reading terminal 'failed' (found during /review-pr round 5).
    if batch_result.needs_retry:
        ctx.exit(1)
