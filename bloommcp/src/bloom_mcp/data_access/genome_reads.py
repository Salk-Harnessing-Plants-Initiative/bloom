"""Which genome version, browser build, genes and annotation builds a genome tool reads."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .gene_reads import stem
from .table_ports import BloomDataReader, Filter, Sort

# `<name>.v<N>`, or `<name>` alone for its newest ready version.
_VERSIONED = re.compile(r"^(?P<name>.+)\.v(?P<version>[1-9]\d{0,8})$")
MAX_GENE_MATCHES = 20
_BUILD_COLUMNS = [
    "id",
    "version_id",
    "build",
    "status",
    "folder",
    "files",
    "gene_count",
]
_GENE_COLUMNS = [
    "browser_build_id",
    "gene_id",
    "gene_name",
    "contig",
    "gene_start",
    "gene_end",
    "strand",
]
_ANNOTATION_COLUMNS = [
    "id",
    "version_id",
    "source",
    "build",
    "status",
    "file_path",
    "file_sha256",
    "file_bytes",
    "gene_count",
    "term_count",
]


class GenomeNotFound(Exception):
    """No ready genome version by this name; the message says what was looked for."""


@dataclass(frozen=True)
class Version:
    id: int
    name: str
    version: int

    @property
    def label(self) -> str:
        return f"{self.name}.v{self.version}"


def find_version(reader: BloomDataReader, genome: str) -> Version:
    """The ready version `genome` names: `<name>.v<N>`, or `<name>`'s newest ready one."""
    genome = genome.strip()
    match = _VERSIONED.match(genome)
    name = match["name"] if match else genome
    references = reader.select(
        "genome_references",
        ["id", "name"],
        [Filter("name", "iequals", name)],
        [Sort("id")],
        2,
        0,
    )
    if not references:
        raise GenomeNotFound(f"Bloom has no genome named '{name}'.")
    filters = [
        Filter("genome_id", "eq", references[0]["id"]),
        Filter("status", "eq", "ready"),
    ]
    if match:
        filters.append(Filter("version", "eq", int(match["version"])))
    versions = reader.select(
        "genome_reference_versions",
        ["id", "version"],
        filters,
        [Sort("version", descending=True)],
        1,
        0,
    )
    if not versions:
        wanted = genome if match else f"{name} (any version)"
        raise GenomeNotFound(f"{wanted} has no ready version in Bloom.")
    row = versions[0]
    return Version(id=row["id"], name=references[0]["name"], version=row["version"])


def browser_build(reader: BloomDataReader, version: Version) -> dict[str, Any] | None:
    """The version's ready browser build (at most one is live), else None."""
    rows = reader.select(
        "genome_browser_builds",
        _BUILD_COLUMNS,
        [Filter("version_id", "eq", version.id), Filter("status", "eq", "ready")],
        [Sort("build", descending=True)],
        1,
        0,
    )
    return rows[0] if rows else None


def find_genes(
    reader: BloomDataReader, build_id: int, name: str
) -> list[dict[str, Any]]:
    """The build's genes whose id, id without a transcript number, or name is `name`,
    ignoring case; whole values only, so MYB41 never matches MYB410."""
    found: dict[str, dict[str, Any]] = {}
    searches = [
        Filter("gene_id", "iequals", v) for v in dict.fromkeys([name, stem(name)])
    ]
    searches.append(Filter("gene_name", "iequals", name))
    for search in searches:
        rows = reader.select(
            "genome_browser_genes",
            _GENE_COLUMNS,
            [Filter("browser_build_id", "eq", build_id), search],
            [Sort("browser_build_id"), Sort("gene_id")],
            MAX_GENE_MATCHES,
            0,
        )
        for row in rows:
            found.setdefault(row["gene_id"], row)
    return sorted(found.values(), key=lambda r: r["gene_id"])[:MAX_GENE_MATCHES]


def annotation_builds(
    reader: BloomDataReader, version: Version
) -> list[dict[str, Any]]:
    """The version's ready annotation builds, the newest per source."""
    rows = reader.select(
        "genome_annotation_builds",
        _ANNOTATION_COLUMNS,
        [Filter("version_id", "eq", version.id), Filter("status", "eq", "ready")],
        [Sort("id")],
        100,
        0,
    )
    newest: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row["source"] not in newest or row["build"] > newest[row["source"]]["build"]:
            newest[row["source"]] = row
    return [newest[s] for s in sorted(newest)]
