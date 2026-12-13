"""Which variant set and samples the genome_variants tool reads."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .genome_reads import Version
from .table_ports import BloomDataReader, Filter, Sort

_SET_COLUMNS = [
    "id",
    "version_id",
    "set_number",
    "name",
    "description",
    "citation",
    "doi",
    "source_url",
    "filters",
    "folder",
    "files",
    "sample_count",
    "variant_count",
]
MAX_SETS = 50


@dataclass(frozen=True)
class Sample:
    name: str
    accession: str | None


@dataclass(frozen=True)
class SampleMatch:
    """The set's samples a list of sample or accession names picks, in the asked order;
    `unmatched` are the names that matched neither."""

    samples: list[Sample]
    unmatched: list[str]


def ready_sets(reader: BloomDataReader, version: Version) -> list[dict[str, Any]]:
    """The version's ready variant sets, newest first."""
    return reader.select(
        "genome_variant_sets",
        _SET_COLUMNS,
        [Filter("version_id", "eq", version.id), Filter("status", "eq", "ready")],
        [Sort("set_number", descending=True)],
        MAX_SETS,
        0,
    )


def find_samples(reader: BloomDataReader, set_id: int, names: list[str]) -> SampleMatch:
    """Each name as one of the set's sample names (exact), else as an accession name
    (ignoring case) for all the set's samples of that accession."""
    names = list(dict.fromkeys(n.strip() for n in names if n.strip()))
    if not names:
        return SampleMatch(samples=[], unmatched=[])
    by_name = {
        row["sample_name"]: row
        for row in _samples(reader, set_id, Filter("sample_name", "in", names))
    }
    picked: dict[str, dict[str, Any]] = {}
    unmatched: list[str] = []
    for name in names:
        if name in by_name:
            picked.setdefault(name, by_name[name])
            continue
        rows = _accession_samples(reader, set_id, name)
        if not rows:
            unmatched.append(name)
        for row in rows:
            picked.setdefault(row["sample_name"], row)
    accessions = _accession_names(reader, {r["accession_id"] for r in picked.values()})
    return SampleMatch(
        samples=[
            Sample(name=n, accession=accessions.get(r["accession_id"]))
            for n, r in picked.items()
        ],
        unmatched=unmatched,
    )


def _samples(
    reader: BloomDataReader, set_id: int, search: Filter, limit: int = 1000
) -> list[dict[str, Any]]:
    return reader.select(
        "genome_variant_samples",
        ["variant_set_id", "sample_name", "accession_id"],
        [Filter("variant_set_id", "eq", set_id), search],
        [Sort("variant_set_id"), Sort("sample_name")],
        limit,
        0,
    )


def _accession_samples(
    reader: BloomDataReader, set_id: int, name: str
) -> list[dict[str, Any]]:
    accessions = reader.select(
        "accessions",
        ["id", "name"],
        [Filter("name", "iequals", name)],
        [Sort("id")],
        10,
        0,
    )
    if not accessions:
        return []
    return _samples(
        reader, set_id, Filter("accession_id", "in", [a["id"] for a in accessions])
    )


def _accession_names(reader: BloomDataReader, ids: set[Any]) -> dict[Any, str]:
    ids.discard(None)
    if not ids:
        return {}
    rows = reader.select(
        "accessions",
        ["id", "name"],
        [Filter("id", "in", sorted(ids))],
        [Sort("id")],
        len(ids),
        0,
    )
    return {r["id"]: r["name"] for r in rows}
