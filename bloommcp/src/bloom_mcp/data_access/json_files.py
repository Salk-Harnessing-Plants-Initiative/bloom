"""Bloom's JSON result files, read by key: which tables hold them, and loading them once.

Claude names a table and row id; the path, bucket and checksum come from the row. A file is
read only while its row is ready, and ready files never change, so each is parsed once.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import threading
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from .file_ports import FileReader

MAX_FILE_BYTES = 25 * 1024**2
# Most a gzipped file may unzip to.
MAX_UNZIPPED_BYTES = 250 * 1024**2
# Parsed files kept in memory, newest use last.
MAX_LOADED = 8
MAX_KEYS_PER_PAGE = 200
MAX_VALUE_CHARS = 100_000


@dataclass(frozen=True)
class JsonTable:
    bucket: str
    path_column: str
    sha_column: str
    bytes_column: str
    # Rows whose file may be read.
    ready_status: str = "ready"
    # The row's genome version, named in the answer.
    version_column: str | None = None


JSON_TABLES: dict[str, JsonTable] = {
    "genome_annotation_builds": JsonTable(
        bucket="genome-references",
        version_column="version_id",
        path_column="file_path",
        sha_column="file_sha256",
        bytes_column="file_bytes",
    ),
}


class JsonFileProblem(Exception):
    """The file is too large, missing, or doesn't match its record; the message says which."""


_loaded: OrderedDict[tuple[str, int], Any] = OrderedDict()
_lock = threading.Lock()


def load(table: str, row: dict[str, Any], reader: FileReader) -> Any:
    """The row's file, parsed; checked against the row's size and SHA-256."""
    key = (table, int(row["id"]))
    with _lock:
        if key in _loaded:
            _loaded.move_to_end(key)
            return _loaded[key]
    source = JSON_TABLES[table]
    size = row.get(source.bytes_column)
    if not isinstance(size, int) or size > MAX_FILE_BYTES:
        raise JsonFileProblem("This file is too large to read here.")
    data = reader.download(source.bucket, row[source.path_column])
    if len(data) != size or hashlib.sha256(data).hexdigest() != row.get(
        source.sha_column
    ):
        raise JsonFileProblem("This file doesn't match Bloom's record of it.")
    try:
        parsed = json.loads(_unzipped(data) if data[:2] == b"\x1f\x8b" else data)
    except (OSError, ValueError, EOFError):
        raise JsonFileProblem("This file isn't valid JSON.") from None
    with _lock:
        _loaded[key] = parsed
        while len(_loaded) > MAX_LOADED:
            _loaded.popitem(last=False)
    return parsed


def _unzipped(data: bytes) -> bytes:
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as unzipping:
        out = unzipping.read(MAX_UNZIPPED_BYTES + 1)
    if len(out) > MAX_UNZIPPED_BYTES:
        raise JsonFileProblem("This file is too large once unzipped to read here.")
    return out


def at(document: Any, path: list[str]) -> Any:
    """The value at `path`, one key (or list index) per step; KeyError names the step."""
    value = document
    for step, key in enumerate(path):
        if isinstance(value, dict) and key in value:
            value = value[key]
        elif (
            isinstance(value, list)
            and key.isascii()
            and key.isdigit()
            and int(key) < len(value)
        ):
            value = value[int(key)]
        else:
            raise KeyError(path[: step + 1])
    return value


def describe(value: Any) -> dict[str, Any]:
    """What a value is without its contents: type, size, and a few keys if a mapping."""
    size = len(json.dumps(value, separators=(",", ":")))
    out: dict[str, Any] = {"type": type(value).__name__, "chars": size}
    if isinstance(value, (dict, list)):
        out["length"] = len(value)
    if isinstance(value, dict):
        out["first_keys"] = sorted(value)[:20]
    return out


def page_of_keys(
    value: Any, cursor: str | None, limit: int
) -> tuple[list[str], str | None]:
    """Up to `limit` keys of a mapping after `cursor`, in sorted order, and the next cursor."""
    if not isinstance(value, dict):
        raise TypeError(type(value).__name__)
    keys = sorted(value)
    if cursor is not None:
        keys = [k for k in keys if k > cursor]
    chosen = keys[:limit]
    return chosen, (chosen[-1] if len(keys) > limit else None)


def fits(value: Any) -> bool:
    return len(json.dumps(value, separators=(",", ":"))) <= MAX_VALUE_CHARS
