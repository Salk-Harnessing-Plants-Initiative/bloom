"""`bloomctl scrna hdf5 download`: fetch a dataset's h5ad, decompressed and checked against its fingerprint."""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path
from typing import Any
from uuid import uuid4

import click
import httpx

from ..credentials import DEFAULT_PROFILE
from . import _object, _session, _subset, _transfer
from ._text import visible

# Postgres's code for a statement cancelled by its time limit.
STATEMENT_TIMEOUT = "57014"


@click.command(name="download")
@click.argument("dataset", required=False)
@click.option(
    "--checksum",
    "fingerprint",
    default=None,
    help="Download the object with this SHA-256 instead of naming a dataset.",
)
@click.option(
    "--out",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Where to write the file (default: the dataset's name, as .h5ad).",
)
@click.option(
    "--sample",
    default=None,
    metavar="LIBRARY",
    help="Write only this library's cells, with the clusters and UMAP of the whole dataset.",
)
@click.option(
    "-p",
    "--profile",
    default=DEFAULT_PROFILE,
    show_default=True,
    help="Credentials profile to use.",
)
def download(dataset: str | None, fingerprint: str | None, out: Path | None,
             sample: str | None, profile: str) -> None:
    """Download a dataset's AnnData file (.h5ad), checked against its recorded SHA-256.

    DATASET is a dataset's name or id. The file is written only once its fingerprint matches.
    With --sample, only that library's cells are written.
    """
    if bool(dataset) == bool(fingerprint):
        raise click.UsageError("Name a DATASET, or pass --checksum; one of the two.")
    if sample is not None and not dataset:
        raise click.UsageError("--sample needs a DATASET, to know which column names libraries.")
    conn = _session.connect(profile)
    if dataset:
        row = _resolve(conn.client, dataset)
        label = f"Dataset {row['name']!r} (id {row['id']})"
        fingerprint = row.get("source_checksum")
        if not fingerprint:
            raise click.ClickException(
                f"{label} records no source file fingerprint, so there is no file to download."
            )
        default_name = f"{_file_name(row['name'])}.h5ad"
        if sample is not None and not _may_hold(conn.client, row["id"], sample):
            raise click.ClickException(
                f"{label} has no cell of library {visible(sample)!r} in Bloom. Nothing was "
                "downloaded."
            )
        if sample is not None:
            default_name = f"{_file_name(row['name'])}_{_file_name(sample)}.h5ad"
    else:
        label = f"The object {fingerprint}"
        default_name = f"{fingerprint}.h5ad"
    try:
        path = _object.object_path(fingerprint)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    dest = out or Path(default_name)
    try:
        if dest.exists():
            if dest.is_dir():
                raise click.ClickException(f"{dest} is a directory; pass --out to name a file.")
            if sample is not None:
                raise click.ClickException(
                    f"{dest} already exists; pass --out to write elsewhere. Nothing was "
                    "downloaded."
                )
            if _object.fingerprint_of(dest) == fingerprint:
                click.echo(f"{dest} is already this file (fingerprint {fingerprint}).")
                return
            raise click.ClickException(
                f"{dest} already exists and holds a different file; pass --out to write elsewhere."
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise click.ClickException(
            f"cannot write to {dest}: {exc.strerror or exc}. Nothing was downloaded."
        ) from exc
    tmp = dest.with_name(f".{dest.name}.{uuid4().hex}.tmp")
    part = dest.with_name(f".{dest.name}.{uuid4().hex}.part.h5ad")
    try:
        with _transfer.open_client() as http:
            got = _fetch_through_expiry(http, conn, profile, path, tmp)
        if got != fingerprint:
            raise click.ClickException(
                f"the downloaded file's fingerprint {got} does not match {fingerprint}; "
                "nothing was saved."
            )
        if sample is not None:
            column = ((row.get("metadata") or {}).get("load_options") or {}).get(
                "sample_column") or "sample"
            n = _subset.write_sample(tmp, part, sample, column, row["id"], fingerprint)
            os.replace(part, dest)
            click.echo(f"Wrote {n:,} cells of {visible(sample)!r} to {visible(str(dest))}\n"
                       f"  from  {fingerprint}\n{_subset.NOTE}")
            return
        os.replace(tmp, dest)
    except _subset.SubsetError as exc:
        raise click.ClickException(f"{exc}. Nothing was saved.") from exc
    except _transfer.NotStored as exc:
        raise click.ClickException(
            f"{label} has no stored file yet: expected {_object.BUCKET}/{path}."
        ) from exc
    except _transfer.SessionExpired as exc:
        raise click.ClickException(f"{exc} Nothing was saved.") from exc
    except (_transfer.TransferError, httpx.HTTPError) as exc:
        raise click.ClickException(
            f"the download stopped: {str(exc) or type(exc).__name__}. Nothing was saved; run it "
            "again."
        ) from exc
    except OSError as exc:
        raise click.ClickException(
            f"could not write {dest}: {exc.strerror or exc}. Nothing was saved."
        ) from exc
    finally:
        tmp.unlink(missing_ok=True)
        part.unlink(missing_ok=True)
    click.echo(f"Downloaded {dest}\n  fingerprint  {fingerprint}")


def _fetch_through_expiry(http, conn, profile: str, path: str, tmp: Path) -> str:
    """Fetch the object, signing in again if the session expires while it is in flight.

    A login lasts about an hour and a large file can take longer. The credentials that made the
    session are on disk, so an expiry part-way is ours to put right. One retry only.
    """
    try:
        return _transfer.download_to(http, conn.endpoint, _object.BUCKET, path, tmp)
    except _transfer.SessionExpired:
        endpoint = _session.connect(profile).endpoint
    return _transfer.download_to(http, endpoint, _object.BUCKET, path, tmp)


def _resolve(client: Any, value: str) -> dict[str, Any]:
    """The one dataset ``value`` names, by id or by name."""
    from .._postgrest import queried

    def fetch(column: str, wanted: Any) -> list[dict[str, Any]]:
        return queried(
            "datasets",
            lambda: client.table("scrna_datasets")
            .select("id, name, source_checksum, metadata")
            .eq(column, wanted)
            .is_("deleted_at", "null")
            .execute()
            .data,
        ) or []

    rows = fetch("id", int(value)) if value.isdigit() else []
    if not rows:
        rows = fetch("name", value)
    if not rows:
        raise click.ClickException(f"No dataset is named or numbered {value!r}.")
    if len(rows) > 1:
        ids = ", ".join(str(r["id"]) for r in rows)
        raise click.ClickException(
            f"More than one dataset is named {value!r} (ids {ids}); pass the id instead."
        )
    return rows[0]


def _may_hold(client: Any, dataset_id: int, sample: str) -> bool:
    """Whether Bloom's cells of the dataset may hold this library, checked before the download.

    False only when its cells record libraries and none is this one. Cells that record none,
    or a check the database stops for time on a large dataset, leave it to the file.
    """
    try:
        return _cells_may_hold(client, dataset_id, sample)
    except click.ClickException as exc:
        if getattr(exc.__cause__, "code", None) != STATEMENT_TIMEOUT:
            raise
    click.echo(f"Bloom took too long to check for library {visible(sample)!r}; the downloaded "
               "file is checked instead.", err=True)
    return True


def _cells_may_hold(client: Any, dataset_id: int, sample: str) -> bool:
    from .._postgrest import queried

    forms = sorted({sample, *(unicodedata.normalize(f, sample) for f in ("NFC", "NFD"))})

    def one(query) -> list[dict[str, Any]]:
        return queried("cells", lambda: query(
            client.table("scrna_cells").select("replicate").eq("dataset_id", dataset_id)
        ).limit(1).execute().data) or []

    if one(lambda q: q.in_("replicate", forms)):
        return True
    return not any(r.get("replicate") is not None for r in one(lambda q: q))


def _file_name(name: str) -> str:
    """A dataset name made safe as a file name: spaces to underscores, no path characters."""
    return re.sub(r'[<>:"/\\|?*]', "", re.sub(r"\s+", "_", name.strip())) or "dataset"
