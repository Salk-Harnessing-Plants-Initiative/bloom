"""Local copies of genome browser builds' files, checked against Bloom's record before use.

A ready build never changes, but a build id can be reused after a database reset, so a copy is
used only while its marker matches the build's file record. Each build is fetched once, in the
background; a call waits up to WAIT_SECONDS for it, then is told to try again shortly. A failed
fetch is logged and given to every call for RETRY_AFTER_SECONDS before it is tried again.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from .file_ports import FileReader

logger = logging.getLogger(__name__)

BUCKET = "genome-references"
# Each role's file name in a build's folder, as `bloomctl genome index` names them.
ROLES = {
    "fasta": "genome.fa.gz",
    "fasta_fai": "genome.fa.gz.fai",
    "fasta_gzi": "genome.fa.gz.gzi",
    "gff3": "genes.gff3.gz",
    "gff3_tbi": "genes.gff3.gz.tbi",
}
MAX_CACHE_BYTES = 10 * 1024**3
WAIT_SECONDS = 60.0
RETRY_AFTER_SECONDS = 600.0
_DONE = "verified"
RETRY_LATER = "Try again later; if it keeps failing, tell the user the Bloom team can look into it."
FOR_THE_TEAM = "Tell the user; the Bloom team needs to look into it."

_lock = threading.Lock()
# Keyed by the build's cache folder; a failure with when it happened (time.monotonic).
_jobs: dict[Path, threading.Thread] = {}
_failures: dict[Path, tuple[Exception, float]] = {}


class GenomePreparing(Exception):
    """The build is still being fetched; ask again shortly."""


class GenomeFileProblem(Exception):
    """A file couldn't be fetched or didn't match Bloom's record; the message names it,
    the remedy says what Claude can do."""

    def __init__(self, message: str, remedy: str = RETRY_LATER) -> None:
        super().__init__(message)
        self.remedy = remedy


def cache_root() -> Path:
    configured = os.environ.get("BLOOMMCP_GENOME_CACHE")
    return Path(configured) if configured else Path(tempfile.gettempdir()) / "genomes"


def build_dir(build_id: int) -> Path:
    return cache_root() / f"build-{int(build_id)}"


def ready_dir(
    build: dict[str, Any], reader: FileReader, wait: float | None = None
) -> Path:
    """The folder holding the build's five checked files; fetches them if needed, waiting
    up to `wait` seconds (WAIT_SECONDS by default)."""
    folder = build_dir(build["id"])
    if _is_ready(folder, build):
        return folder
    with _lock:
        if _is_ready(folder, build):
            return folder
        _raise_recent_failure(folder)
        job = _jobs.get(folder)
        if job is None or not job.is_alive():
            job = threading.Thread(
                target=_fetch_job, args=(dict(build), reader, folder), daemon=True
            )
            _jobs[folder] = job
            job.start()
    job.join(WAIT_SECONDS if wait is None else wait)
    if job.is_alive():
        raise GenomePreparing()
    with _lock:
        _raise_recent_failure(folder)
    if not _is_ready(folder, build):
        raise GenomeFileProblem("The genome's files couldn't be fetched.")
    return folder


def _raise_recent_failure(folder: Path) -> None:
    """Raise the folder's last failure if it is recent; forget an older one. Under _lock."""
    failure = _failures.get(folder)
    if failure is None:
        return
    problem, when = failure
    if time.monotonic() - when < RETRY_AFTER_SECONDS:
        raise problem
    del _failures[folder]


def _expected(build: dict[str, Any]) -> dict[str, Any]:
    """What the marker holds once the build's files are checked."""
    files = build.get("files") or {}
    return {
        "build_id": build["id"],
        "folder": build["folder"],
        "files": {
            role: {"sha256": files[role]["sha256"], "bytes": int(files[role]["bytes"])}
            for role in ROLES
            if role in files
        },
    }


def _is_ready(folder: Path, build: dict[str, Any]) -> bool:
    """Whether the folder's marker matches the build's current file record."""
    try:
        return json.loads((folder / _DONE).read_text()) == _expected(build)
    except (OSError, ValueError):
        return False


def _fetch_job(build: dict[str, Any], reader: FileReader, folder: Path) -> None:
    try:
        _fetch(build, reader, folder)
    except Exception as exc:  # noqa: BLE001 - handed to the waiting call
        if isinstance(exc, GenomeFileProblem):
            problem = exc
            logger.warning(
                "genome build %s (%s): %s", build.get("id"), build.get("folder"), exc
            )
        else:
            problem = GenomeFileProblem("The genome's files couldn't be fetched.")
            logger.exception(
                "genome build %s (%s): fetch failed",
                build.get("id"),
                build.get("folder"),
            )
        with _lock:
            _failures[folder] = (problem, time.monotonic())
    finally:
        with _lock:
            _jobs.pop(folder, None)


def _fetch(build: dict[str, Any], reader: FileReader, folder: Path) -> None:
    files = build.get("files") or {}
    if set(files) != set(ROLES):
        raise GenomeFileProblem("This build's file record is incomplete.", FOR_THE_TEAM)
    needed = sum(int(files[r]["bytes"]) for r in ROLES)
    if _cached_bytes() + needed > MAX_CACHE_BYTES:
        raise GenomeFileProblem(
            "bloommcp's genome cache is full.",
            "Tell the user; the Bloom team needs to make room in bloommcp's genome cache.",
        )
    folder.mkdir(parents=True, exist_ok=True)
    for role, name in ROLES.items():
        data = reader.download(BUCKET, f"{build['folder']}/{name}")
        expected = files[role]
        if (
            len(data) != int(expected["bytes"])
            or hashlib.sha256(data).hexdigest() != expected["sha256"]
        ):
            raise GenomeFileProblem(
                f"{name} doesn't match Bloom's record of it.", FOR_THE_TEAM
            )
        _write(folder / name, data)
    _write(folder / _DONE, json.dumps(_expected(build)).encode())


def _write(target: Path, data: bytes) -> None:
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=".part-")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _cached_bytes() -> int:
    root = cache_root()
    if not root.exists():
        return 0
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
