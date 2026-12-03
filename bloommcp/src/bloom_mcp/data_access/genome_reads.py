"""Which genome version, browser build, genes and annotation builds a genome tool reads."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .table_ports import BloomDataReader, Filter, Sort

# `<name>.v<N>`, or `<name>` alone for its newest ready version.
_VERSIONED = re.compile(r"^(?P<name>.+)\.v(?P<version>[1-9]\d{0,8})$")
# A transcript number on the end of an id: Chr1_g000010.t1 (Helixer), AT4G28110.1.
_TRANSCRIPT = re.compile(r"^(?P<gene>.+)\.(?:t)?(?P<number>\d+)$", re.IGNORECASE)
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


def ready_builds(
    reader: BloomDataReader, version_ids: list[int] | None = None
) -> list[tuple[Version, dict[str, Any]]]:
    """Each ready genome version's ready browser build (the newest), by version label;
    only `version_ids`' when given."""
    filters = [Filter("status", "eq", "ready")]
    if version_ids is not None:
        filters.append(Filter("version_id", "in", list(version_ids)))
    builds = reader.select(
        "genome_browser_builds", _BUILD_COLUMNS, filters, [Sort("id")], 500, 0
    )
    newest: dict[int, dict[str, Any]] = {}
    for build in builds:
        held = newest.get(build["version_id"])
        if held is None or build["build"] > held["build"]:
            newest[build["version_id"]] = build
    if not newest:
        return []
    versions = reader.select(
        "genome_reference_versions",
        ["id", "genome_id", "version"],
        [Filter("id", "in", list(newest)), Filter("status", "eq", "ready")],
        [Sort("id")],
        500,
        0,
    )
    references = reader.select(
        "genome_references",
        ["id", "name"],
        [Filter("id", "in", sorted({v["genome_id"] for v in versions}))],
        [Sort("id")],
        500,
        0,
    )
    names = {r["id"]: r["name"] for r in references}
    found = [
        (
            Version(id=v["id"], name=names[v["genome_id"]], version=v["version"]),
            newest[v["id"]],
        )
        for v in versions
        if v["genome_id"] in names
    ]
    return sorted(found, key=lambda pair: pair[0].label)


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


@dataclass(frozen=True)
class GeneMatch:
    """Genes found for what was asked; `transcript` is set when it was a transcript id."""

    asked: str
    rows: list[dict[str, Any]]
    transcript: str | None = None

    def note(self, label: str) -> str | None:
        """How the answer's gene relates to what was asked, when not by its own id. A
        transcript is named only as read from its id; the caller checks it exists."""
        if len(self.rows) != 1:
            return None
        gene_id = self.rows[0]["gene_id"]
        if self.transcript is not None:
            return f"{self.asked} was read as a transcript of gene {gene_id} in {label}"
        if self.asked.lower() != gene_id.lower():
            return f"{self.asked} is gene {gene_id} in {label} (by name)."
        return None

    @property
    def transcript_number(self) -> str | None:
        match = _TRANSCRIPT.match(self.transcript) if self.transcript else None
        return match["number"] if match else None


def find_genes(reader: BloomDataReader, build_id: int, name: str) -> GeneMatch:
    """The build's genes whose id or name is `name`, ignoring case; whole values only, so
    MYB41 never matches MYB410. Failing that, `name` read as a transcript id: its gene,
    when the build has a gene by that id."""
    name = name.strip()
    rows = _genes(reader, build_id, Filter("gene_id", "iequals", name))
    rows += _genes(reader, build_id, Filter("gene_name", "iequals", name))
    if rows:
        unique = {row["gene_id"]: row for row in rows}
        found = sorted(unique.values(), key=lambda r: r["gene_id"])
        return GeneMatch(asked=name, rows=found[:MAX_GENE_MATCHES])
    transcript = _TRANSCRIPT.match(name)
    if transcript is None:
        return GeneMatch(asked=name, rows=[])
    rows = _genes(reader, build_id, Filter("gene_id", "iequals", transcript["gene"]))
    return GeneMatch(asked=name, rows=rows, transcript=name if rows else None)


def version_label(reader: BloomDataReader, version_id: int) -> str | None:
    """`<name>.v<N>` of a genome version, by its id."""
    versions = reader.select(
        "genome_reference_versions",
        ["id", "genome_id", "version"],
        [Filter("id", "eq", version_id)],
        [Sort("id")],
        1,
        0,
    )
    if not versions:
        return None
    references = reader.select(
        "genome_references",
        ["id", "name"],
        [Filter("id", "eq", versions[0]["genome_id"])],
        [Sort("id")],
        1,
        0,
    )
    if not references:
        return None
    return f"{references[0]['name']}.v{versions[0]['version']}"


def transcript_gene(name: str) -> str | None:
    """The gene id `name` would be if it were a transcript id, else None."""
    match = _TRANSCRIPT.match(name.strip())
    return match["gene"] if match else None


def _genes(
    reader: BloomDataReader, build_id: int, search: Filter
) -> list[dict[str, Any]]:
    return reader.select(
        "genome_browser_genes",
        _GENE_COLUMNS,
        [Filter("browser_build_id", "eq", build_id), search],
        [Sort("browser_build_id"), Sort("gene_id")],
        MAX_GENE_MATCHES,
        0,
    )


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
