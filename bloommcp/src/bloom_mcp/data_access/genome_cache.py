"""Local copies of genome browser builds' files (and variant set pieces, see variant_files),
checked against Bloom's record before use.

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
from typing import Any, Callable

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
# Keyed by the files' marker; a failure with when it happened (time.monotonic).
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
    prepare(
        folder / _DONE,
        _expected(build),
        lambda: _fetch(build, reader, folder),
        f"genome build {build.get('id')} ({build.get('folder')})",
        wait,
    )
    return folder


def prepare(
    marker: Path,
    expected: dict[str, Any],
    fetch: Callable[[], None],
    what: str,
    wait: float | None = None,
) -> None:
    """Return once `marker` holds `expected`, running `fetch` (which writes the marker last)
    once in the background if it doesn't; waits up to `wait` seconds (WAIT_SECONDS by
    default). `what` names the files in the log."""
    if _matches(marker, expected):
        return
    with _lock:
        if _matches(marker, expected):
            return
        _raise_recent_failure(marker)
        job = _jobs.get(marker)
        if job is None or not job.is_alive():
            job = threading.Thread(
                target=_fetch_job, args=(fetch, marker, what), daemon=True
            )
            _jobs[marker] = job
            job.start()
    job.join(WAIT_SECONDS if wait is None else wait)
    if job.is_alive():
        raise GenomePreparing()
    with _lock:
        _raise_recent_failure(marker)
    if not _matches(marker, expected):
        raise GenomeFileProblem("The genome's files couldn't be fetched.")


def _raise_recent_failure(marker: Path) -> None:
    """Raise the marker's last failure if it is recent; forget an older one. Under _lock."""
    failure = _failures.get(marker)
    if failure is None:
        return
    problem, when = failure
    if time.monotonic() - when < RETRY_AFTER_SECONDS:
        raise problem
    del _failures[marker]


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


def _matches(marker: Path, expected: dict[str, Any]) -> bool:
    """Whether the marker holds `expected`, the files' current record."""
    try:
        return json.loads(marker.read_text()) == expected
    except (OSError, ValueError):
        return False


def _fetch_job(fetch: Callable[[], None], marker: Path, what: str) -> None:
    try:
        fetch()
    except Exception as exc:  # noqa: BLE001 - handed to the waiting call
        if isinstance(exc, GenomeFileProblem):
            problem = exc
            logger.warning("%s: %s", what, exc)
        else:
            problem = GenomeFileProblem("The genome's files couldn't be fetched.")
            logger.exception("%s: fetch failed", what)
        with _lock:
            _failures[marker] = (problem, time.monotonic())
    finally:
        with _lock:
            _jobs.pop(marker, None)


def _fetch(build: dict[str, Any], reader: FileReader, folder: Path) -> None:
    files = build.get("files") or {}
    if set(files) != set(ROLES):
        raise GenomeFileProblem("This build's file record is incomplete.", FOR_THE_TEAM)
    check_room(sum(int(files[r]["bytes"]) for r in ROLES))
    folder.mkdir(parents=True, exist_ok=True)
    for role, name in ROLES.items():
        data = reader.download(BUCKET, f"{build['folder']}/{name}")
        write(folder / name, checked(data, files[role], name))
    write(folder / _DONE, json.dumps(_expected(build)).encode())


def check_room(needed: int) -> None:
    """Refuse a fetch that would take the cache past MAX_CACHE_BYTES."""
    if _cached_bytes() + needed > MAX_CACHE_BYTES:
        raise GenomeFileProblem(
            "bloommcp's genome cache is full.",
            "Tell the user; the Bloom team needs to make room in bloommcp's genome cache.",
        )


def checked(data: bytes, expected: dict[str, Any], name: str) -> bytes:
    """`data`, if its size and SHA-256 match Bloom's record of it."""
    if (
        len(data) != int(expected["bytes"])
        or hashlib.sha256(data).hexdigest() != expected["sha256"]
    ):
        raise GenomeFileProblem(
            f"{name} doesn't match Bloom's record of it.", FOR_THE_TEAM
        )
    return data


def write(target: Path, data: bytes) -> None:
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
