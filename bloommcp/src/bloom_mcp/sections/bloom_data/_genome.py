"""What the genome tools share: the version and build read, with fetch errors Claude can act
on, and browser links."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from pydantic import BaseModel

from bloom_mcp.contract.errors import BloomMCPError
from bloom_mcp.data_access import genome_cache, genome_reads
from bloom_mcp.data_access.genome_reads import GenomeNotFound, Version
from bloom_mcp.tools import _ports

from ._common import fix_request

BROWSER_PAGE = "/app/jbrowse?genome={genome}&loc={loc}"
GENOME_HELP = (
    "A genome version as <name>.v<N> (e.g. athaliana.col-0.hpiv02.v1), or <name> for its "
    "newest ready version; genome_references lists the names."
)


class Source(BaseModel):
    genome: str
    browser_build: int
    browser_build_id: int


@dataclass(frozen=True)
class Opened:
    version: Version
    build: dict[str, Any]
    folder: Path

    @property
    def source(self) -> Source:
        return Source(
            genome=self.version.label,
            browser_build=self.build["build"],
            browser_build_id=self.build["id"],
        )


def find_version(genome: str) -> Version:
    try:
        return genome_reads.find_version(_ports.table_reader(), genome)
    except GenomeNotFound as exc:
        raise fix_request(
            str(exc), "Read genome_references and genome_reference_versions for names."
        ) from None


def open_build(genome: str) -> Opened:
    """The genome's ready browser build, with its files fetched and checked."""
    version = find_version(genome)
    build = genome_reads.browser_build(_ports.table_reader(), version)
    if build is None:
        raise BloomMCPError(
            code="tool_error",
            message=f"{version.label} has no genome browser build yet, so it can't be "
            "read by region.",
            remedy="Tell the user; the Bloom team can build it with bloomctl genome index.",
        )
    with cache_errors(version.label):
        folder = genome_cache.ready_dir(build, _ports.file_reader())
    return Opened(version=version, build=build, folder=folder)


@contextmanager
def cache_errors(label: str) -> Iterator[None]:
    """Fetch problems of `label`'s cached files as errors Claude can act on."""
    try:
        yield
    except genome_cache.GenomePreparing:
        raise BloomMCPError(
            code="tool_error",
            message=f"Bloom is preparing {label}'s files for reading (first use).",
            remedy="Ask again in a minute.",
        ) from None
    except genome_cache.GenomeFileProblem as exc:
        raise BloomMCPError(
            code="tool_error", message=f"{label}: {exc}", remedy=exc.remedy
        ) from None


def browser_link(version: Version, loc: str) -> str | None:
    site = (os.environ.get("SITE_URL") or "").strip().rstrip("/")
    if not site:
        return None
    return site + BROWSER_PAGE.format(
        genome=quote(version.label, safe=""), loc=quote(loc, safe=":.")
    )


def region_loc(contig: str, start: int, end: int) -> str:
    return f"{contig}:{start}..{end}"
