"""`bloomctl genome variants download`: a set's pieces and its samples, checked against Bloom.

Each piece and index is streamed to a hidden name, compared with the SHA-256 and size the set
recorded, and only then moved into place; a file already there with the right content is kept,
and a different one is never overwritten. samples.tsv lists each sample and its accession.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from uuid import uuid4

import click
import httpx

from ...credentials import DEFAULT_PROFILE
from ...scrna import _session, _transfer
from ...scrna._text import visible
from .. import _files
from ..download import NAMED, Unavailable, _fetch_through_expiry, ready_version


@click.command(name="download")
@click.argument("genome")
@click.option("--set", "set_number", type=click.IntRange(min=1), required=True,
              help="The set's number, as `bloomctl genome variants list` shows it (s1 is 1).")
@click.option("--to", "to", type=click.Path(file_okay=False, path_type=Path), default=Path("."),
              show_default=True, help="The folder to write the files to.")
@click.option("-p", "--profile", default=DEFAULT_PROFILE, show_default=True,
              help="Credentials profile to use.")
def download(genome: str, set_number: int, to: Path, profile: str) -> None:
    """Download variant set --set of GENOME (NAME.vN): its pieces, indexes and samples.tsv.

    Exits 3 when the set isn't ready or a file doesn't match Bloom's record, and 1 for anything
    else, such as a network error.
    """
    from ..._postgrest import queried

    named = NAMED.fullmatch(genome)
    if (named is None or named["version"] is None
            or not _files.NAME_RULE.match(named["name"])):
        raise click.UsageError(f"GENOME must be a genome version, NAME.vN ({_files.NAME_HELP}).")
    conn = _session.connect(profile)
    version = ready_version(conn.client, named["name"], named["version"])
    exact = f"{named['name']}.v{version['version']}"
    rows = queried("the variant set", lambda: conn.client.table("genome_variant_sets")
                   .select("id, folder, files, status").eq("version_id", version["id"])
                   .eq("set_number", set_number).execute().data) or []
    if not rows or rows[0]["status"] != "ready":
        state = rows[0]["status"] if rows else "missing"
        raise Unavailable(f"{exact} has no ready variant set s{set_number} ({state}).")
    found = rows[0]
    to.mkdir(parents=True, exist_ok=True)
    with _transfer.open_client() as http:
        for name in sorted(found["files"]):
            record = found["files"][name]
            conn = _fetch(http, conn, profile, f"{found['folder']}/{name}", to / name,
                          (record["sha256"], record["bytes"]))
    _write_samples(conn.client, found["id"], to / "samples.tsv")
    click.echo(f"{exact} variant set s{set_number}: {len(found['files']) // 2} piece(s) in {to}")


def _fetch(http, conn, profile: str, path: str, final: Path, expected: tuple[str, int]):
    if final.exists():
        if final.stat().st_size == expected[1] and _files.sha256_of(final) == expected[0]:
            click.echo(f"{final} is already in place; kept.", err=True)
            return conn
        raise Unavailable(f"{final} already exists and holds a different file; nothing was "
                          "overwritten.")
    tmp = final.with_name(f".{final.name}.{uuid4().hex}.tmp")
    try:
        conn, got = _fetch_through_expiry(http, conn, profile, path, tmp)
        if got != expected:
            raise Unavailable(f"{final.name} doesn't match Bloom's record; it was not saved.")
        os.replace(tmp, final)
    except (_transfer.TransferError, httpx.HTTPError) as exc:
        raise click.ClickException(
            f"the download of {final.name} stopped: {visible(str(exc) or type(exc).__name__)}; "
            "run the same command again: files already in place are kept."
        ) from exc
    finally:
        tmp.unlink(missing_ok=True)
    return conn


def _write_samples(client: Any, set_id: int, dest: Path) -> None:
    from ..._postgrest import queried

    samples = queried("the set's samples", lambda: client.table("genome_variant_samples")
                      .select("sample_name, accession_id").eq("variant_set_id", set_id)
                      .execute().data) or []
    ids = sorted({s["accession_id"] for s in samples if s["accession_id"] is not None})
    names: dict[int, str] = {}
    for start in range(0, len(ids), 200):
        chunk = ids[start:start + 200]
        for row in queried("accessions", lambda chunk=chunk: client.table("accessions")
                           .select("id, name").in_("id", chunk).execute().data) or []:
            names[row["id"]] = row["name"]
    lines = ["sample\taccession"] + [
        f"{s['sample_name']}\t{names.get(s['accession_id'], '')}"
        for s in sorted(samples, key=lambda s: s["sample_name"])
    ]
    text = "\n".join(lines) + "\n"
    if dest.exists():
        if dest.read_text() == text:
            return
        raise Unavailable(f"{dest} already exists and holds something else; nothing was "
                          "overwritten.")
    tmp = dest.with_name(f".{dest.name}.{uuid4().hex}.tmp")
    tmp.write_text(text)
    os.replace(tmp, dest)
