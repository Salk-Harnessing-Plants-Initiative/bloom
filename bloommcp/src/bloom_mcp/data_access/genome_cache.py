"""Local copies of genome browser builds' files, checked against Bloom's record before use.

A ready build never changes, so a copy never goes stale. Each build is fetched once, in the
background; a call waits up to WAIT_SECONDS for it, then is told to try again shortly.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from .file_ports import FileReader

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
_DONE = "verified"

_lock = threading.Lock()
# Keyed by the build's cache folder.
_jobs: dict[Path, threading.Thread] = {}
_failures: dict[Path, Exception] = {}


class GenomePreparing(Exception):
    """The build is still being fetched; ask again shortly."""


class GenomeFileProblem(Exception):
    """A file couldn't be fetched or didn't match Bloom's record; the message names it."""


def cache_root() -> Path:
    configured = os.environ.get("BLOOMMCP_GENOME_CACHE")
    return Path(configured) if configured else Path(tempfile.gettempdir()) / "genomes"


def build_dir(build_id: int) -> Path:
    return cache_root() / f"build-{int(build_id)}"


def ready_dir(build: dict[str, Any], reader: FileReader) -> Path:
    """The folder holding the build's five checked files; fetches them if needed."""
    folder = build_dir(build["id"])
    if (folder / _DONE).exists():
        return folder
    with _lock:
        if (folder / _DONE).exists():
            return folder
        failure = _failures.pop(folder, None)
        if failure is not None:
            raise failure
        job = _jobs.get(folder)
        if job is None or not job.is_alive():
            job = threading.Thread(
                target=_fetch_job, args=(dict(build), reader, folder), daemon=True
            )
            _jobs[folder] = job
            job.start()
    job.join(WAIT_SECONDS)
    if job.is_alive():
        raise GenomePreparing()
    with _lock:
        failure = _failures.pop(folder, None)
    if failure is not None:
        raise failure
    if not (folder / _DONE).exists():
        raise GenomeFileProblem("The genome's files couldn't be fetched.")
    return folder


def _fetch_job(build: dict[str, Any], reader: FileReader, folder: Path) -> None:
    try:
        _fetch(build, reader, folder)
    except Exception as exc:  # noqa: BLE001 - handed to the waiting call
        problem = (
            exc
            if isinstance(exc, GenomeFileProblem)
            else GenomeFileProblem("The genome's files couldn't be fetched.")
        )
        with _lock:
            _failures[folder] = problem
    finally:
        with _lock:
            _jobs.pop(folder, None)


def _fetch(build: dict[str, Any], reader: FileReader, folder: Path) -> None:
    files = build.get("files") or {}
    if set(files) != set(ROLES):
        raise GenomeFileProblem("This build's file record is incomplete.")
    needed = sum(int(files[r]["bytes"]) for r in ROLES)
    if _cached_bytes() + needed > MAX_CACHE_BYTES:
        raise GenomeFileProblem("bloommcp's genome cache is full.")
    folder.mkdir(parents=True, exist_ok=True)
    for role, name in ROLES.items():
        data = reader.download(BUCKET, f"{build['folder']}/{name}")
        expected = files[role]
        if (
            len(data) != int(expected["bytes"])
            or hashlib.sha256(data).hexdigest() != expected["sha256"]
        ):
            raise GenomeFileProblem(f"{name} doesn't match Bloom's record of it.")
        _write(folder / name, data)
    (folder / _DONE).write_text("ok\n")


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
