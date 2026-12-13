"""The genome a VCF is checked against: its browser build's bgzip FASTA and indexes.

The browser build holds the version's FASTA in bgzip with its .fai (contig names and lengths) and
.gzi, so a REF allele can be read at any position without unpacking the genome. The three files
are downloaded into the work folder and checked against the SHA-256 and size Bloom recorded.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

import click
import httpx

from ...scrna import _transfer
from ...scrna._text import visible
from ..download import Unavailable, _fetch_through_expiry

# The browser build's files a VCF is checked against, by role.
ROLES = {"fasta": "genome.fa.gz", "fasta_fai": "genome.fa.gz.fai",
         "fasta_gzi": "genome.fa.gz.gzi"}


@dataclass
class Reference:
    lengths: dict[str, int]
    sequence: Callable[[str, int, int], str]


def ready_build(client: Any, version: dict[str, Any], exact: str) -> dict[str, Any]:
    """The version's ready browser build; refuse a version that has none."""
    from ..._postgrest import queried

    builds = queried(
        "the version's browser builds",
        lambda: client.table("genome_browser_builds").select("id, build, folder, files")
        .eq("version_id", version["id"]).eq("status", "ready").execute().data,
    ) or []
    if not builds:
        raise Unavailable(f"{exact} has no browser build, which a VCF is checked against; run "
                          f"`bloomctl genome index {exact}` first. Nothing was started.")
    return builds[0]


def fetch(http, conn, profile: str, build: dict[str, Any], exact: str, into: Path):
    """Download and check the three files; returns the session and the Reference."""
    for role, name in ROLES.items():
        expected = (build["files"][role]["sha256"], build["files"][role]["bytes"])
        tmp = into / f".{name}.{uuid4().hex}.tmp"
        try:
            conn, got = _fetch_through_expiry(http, conn, profile,
                                              f"{build['folder']}/{name}", tmp)
        except (_transfer.TransferError, httpx.HTTPError) as exc:
            tmp.unlink(missing_ok=True)
            raise click.ClickException(
                f"{exact}'s {name} could not be downloaded: "
                f"{visible(str(exc) or type(exc).__name__)}. Run the same command again."
            ) from exc
        if got != expected:
            tmp.unlink(missing_ok=True)
            raise Unavailable(f"{exact}'s {name} doesn't match Bloom's record; nothing was "
                              "started.")
        tmp.rename(into / name)
    return conn, open_reference(into / ROLES["fasta"])


def open_reference(fasta: Path) -> Reference:
    """A bgzip FASTA beside its .fai and .gzi, read by position."""
    import pysam

    handle = pysam.FastaFile(str(fasta))
    lengths = dict(zip(handle.references, handle.lengths))
    return Reference(lengths=lengths,
                     sequence=lambda contig, start, end: handle.fetch(contig, start, end))
