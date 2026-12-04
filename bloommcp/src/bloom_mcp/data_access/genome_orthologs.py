"""Orthologs of genome genes: each gene's orthogroup in `genes`, the group's members by
species, and where members are in Bloom's genome browser builds.

A genome gene is its `genes` row by id; an Arabidopsis genome id (AT4G28110) is stored with
its annotation (AT4G28110.Araport11.447). Members are placed by gene id across every ready
build, never by assembly: an assembly's species can be missing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from typing import Any

from Bio.Align import PairwiseAligner, substitution_matrices

from .genome_reads import Version
from .table_ports import BloomDataReader, Filter, Sort

MAX_MEMBERS = 200
NO_SPECIES = "species not recorded"
# PostgREST's in list stays short enough for the gateway's URL limit; one read's rows.
_IN_CHUNK = 200
# Arabidopsis ids looked up by prefix in one read.
_PREFIX_CHUNK = 50
_MAX_ROWS = 1000
_GROUPS_PER_READ = _MAX_ROWS // MAX_MEMBERS
_COLUMNS = {
    "genes": ["gene_id", "ortho_group", "reference_id"],
    "assemblies": ["id", "species_id"],
    "species": ["id", "common_name", "genus", "species"],
    "genome_browser_genes": [
        "browser_build_id",
        "gene_id",
        "gene_name",
        "contig",
        "gene_start",
        "gene_end",
        "strand",
    ],
}
_ORDER = {
    "genes": [Sort("gene_id")],
    "genome_browser_genes": [Sort("browser_build_id"), Sort("gene_id")],
}
_BARE_AGI = re.compile(r"^AT[1-5CM]G\d{5}$", re.IGNORECASE)
_ANNOTATED_AGI = re.compile(r"^(AT[1-5CM]G\d{5})\..+$", re.IGNORECASE)


@dataclass(frozen=True)
class Orthogroup:
    name: str
    members: list[dict[str, Any]]
    complete: bool


@dataclass(frozen=True)
class Placed:
    member: dict[str, Any]
    version: Version
    build: dict[str, Any]
    gene: dict[str, Any]


def genes_rows(
    reader: BloomDataReader, gene_ids: list[str]
) -> dict[str, dict[str, Any]]:
    """Each genome gene id's `genes` row, when it has one: by id, or an Arabidopsis id by
    its annotated form."""
    wanted = list(dict.fromkeys(gene_ids))
    found: dict[str, dict[str, Any]] = {}
    for chunk in _chunks(wanted, _IN_CHUNK):
        for row in _select(
            reader, "genes", [Filter("gene_id", "in", chunk)], len(chunk)
        ):
            found[row["gene_id"]] = row
    bare = [g for g in wanted if g not in found and _BARE_AGI.match(g)]
    for chunk in _chunks(bare, _PREFIX_CHUNK):
        prefixes = [g + "." for g in chunk]
        rows = _select(
            reader,
            "genes",
            [Filter("gene_id", "istarts_with_any", prefixes)],
            _MAX_ROWS,
        )
        for gene_id in chunk:
            first = next(
                (r for r in rows if _agi_of(r["gene_id"]) == gene_id.upper()), None
            )
            if first is not None:
                found[gene_id] = first
    return found


def _agi_of(gene_id: str) -> str | None:
    match = _ANNOTATED_AGI.match(gene_id)
    return match.group(1).upper() if match else None


def orthogroups(reader: BloomDataReader, names: list[str]) -> dict[str, Orthogroup]:
    """Each orthogroup's members (at most MAX_MEMBERS), several groups per read."""
    groups: dict[str, Orthogroup] = {}
    for chunk in _chunks(list(dict.fromkeys(names)), _GROUPS_PER_READ):
        rows = _select(
            reader, "genes", [Filter("ortho_group", "in", chunk)], _MAX_ROWS + 1
        )
        if len(rows) > _MAX_ROWS:
            for name in chunk:
                groups[name] = _one_group(reader, name)
            continue
        for name in chunk:
            members = [r for r in rows if r["ortho_group"] == name]
            groups[name] = Orthogroup(
                name, members[:MAX_MEMBERS], complete=len(members) <= MAX_MEMBERS
            )
    return groups


def _one_group(reader: BloomDataReader, name: str) -> Orthogroup:
    rows = _select(
        reader, "genes", [Filter("ortho_group", "eq", name)], MAX_MEMBERS + 1
    )
    return Orthogroup(name, rows[:MAX_MEMBERS], complete=len(rows) <= MAX_MEMBERS)


def species_names(
    reader: BloomDataReader, members: list[dict[str, Any]]
) -> dict[int, str]:
    """Each member assembly's species name (genus species), by assembly id."""
    assembly_ids = sorted({m["reference_id"] for m in members if m.get("reference_id")})
    if not assembly_ids:
        return {}
    assemblies = _select(
        reader, "assemblies", [Filter("id", "in", assembly_ids)], len(assembly_ids)
    )
    species_ids = sorted({a["species_id"] for a in assemblies if a.get("species_id")})
    species = (
        _select(reader, "species", [Filter("id", "in", species_ids)], len(species_ids))
        if species_ids
        else []
    )
    labels = {s["id"]: _species_label(s) for s in species}
    return {
        a["id"]: labels[a["species_id"]]
        for a in assemblies
        if a.get("species_id") in labels
    }


def by_species(members: list[dict[str, Any]], names: dict[int, str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for member in members:
        label = names.get(member.get("reference_id"), NO_SPECIES)
        counts[label] = counts.get(label, 0) + 1
    return counts


def browser_id(member_id: str) -> str:
    """The id a member has in a genome browser build: an Arabidopsis id without its
    annotation suffix, any other as it is."""
    match = _ANNOTATED_AGI.match(member_id)
    return match.group(1).upper() if match else member_id


def place(
    reader: BloomDataReader,
    members: list[dict[str, Any]],
    builds: list[tuple[Version, dict[str, Any]]],
) -> list[Placed]:
    """Members found in the builds, sorted by genome version and gene id."""
    if not members or not builds:
        return []
    by_build = {build["id"]: (version, build) for version, build in builds}
    by_id: dict[str, list[dict[str, Any]]] = {}
    for member in members:
        by_id.setdefault(browser_id(member["gene_id"]), []).append(member)
    placed = []
    for chunk in _chunks(list(by_id), _IN_CHUNK):
        rows = _select(
            reader,
            "genome_browser_genes",
            [
                Filter("browser_build_id", "in", list(by_build)),
                Filter("gene_id", "in", chunk),
            ],
            _MAX_ROWS,
        )
        for gene in rows:
            version, build = by_build[gene["browser_build_id"]]
            for member in by_id.get(gene["gene_id"], []):
                placed.append(Placed(member, version, build, gene))
    return sorted(placed, key=lambda p: (p.version.label, p.gene["gene_id"]))


def _select(
    reader: BloomDataReader, table: str, filters: list[Filter], limit: int
) -> list[dict[str, Any]]:
    order = _ORDER.get(table, [Sort("id")])
    return reader.select(table, _COLUMNS[table], filters, order, limit, 0)


def _species_label(row: dict[str, Any]) -> str:
    named = " ".join(p for p in (row.get("genus"), row.get("species")) if p)
    return named or row.get("common_name") or NO_SPECIES


def _chunks(values: list[Any], size: int) -> list[list[Any]]:
    return [values[i : i + size] for i in range(0, len(values), size)]


@dataclass(frozen=True)
class Identity:
    """identity: identical / aligned residue pairs (gaps not counted); coverage: aligned
    residues / that protein's length, for the query and the target."""

    identity: float
    query_coverage: float
    target_coverage: float


def protein_identity(query: str, target: str) -> Identity | None:
    """A global BLOSUM62 alignment's identity and coverages; stop codons dropped first.
    None when either protein is empty."""
    query, target = query.rstrip("*"), target.rstrip("*")
    if not query or not target:
        return None
    counts = _aligner().align(query, target)[0].counts()
    aligned = counts.identities + counts.mismatches
    if not aligned:
        return Identity(0.0, 0.0, 0.0)
    return Identity(
        round(counts.identities / aligned, 3),
        round(aligned / len(query), 3),
        round(aligned / len(target), 3),
    )


@cache
def _aligner() -> PairwiseAligner:
    return PairwiseAligner(
        mode="global",
        substitution_matrix=substitution_matrices.load("BLOSUM62"),
        open_gap_score=-10,
        extend_gap_score=-0.5,
    )
