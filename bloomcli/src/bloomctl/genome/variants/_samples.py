"""Which samples a set keeps, and which Bloom accession each one is.

`--keep-samples` is a text file with one VCF sample name per line. `--accessions` is a
tab-separated file with a header line `sample<TAB>accession`, one row per sample that is a Bloom
accession; samples it leaves out are stored with no accession and listed. Every accession named
must already be in Bloom, which is checked before the VCF is read.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..download import Unavailable
from ._vcf import VcfProblem

# How many accession names are looked up in one request.
LOOKUP_BATCH = 200
# Bloom takes at most this many samples in one call.
SAMPLE_BATCH = 5000


def _lines(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise VcfProblem(f"{path.name} could not be read: {exc}") from exc
    return [line.rstrip("\r") for line in text.split("\n")]


def keep_list(path: Path) -> tuple[str, ...]:
    names = [line.strip() for line in _lines(path) if line.strip()]
    if not names:
        raise VcfProblem(f"{path.name} names no samples")
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        raise VcfProblem(f"{path.name} names {repeated[0]} more than once")
    return tuple(names)


def accession_map(path: Path) -> dict[str, str]:
    """sample -> accession name, from the TSV."""
    rows = [line for line in _lines(path) if line.strip()]
    if not rows or rows[0].split("\t") != ["sample", "accession"]:
        raise VcfProblem(f"{path.name} must start with the header line sample<TAB>accession")
    mapping: dict[str, str] = {}
    for number, row in enumerate(rows[1:], 2):
        columns = row.split("\t")
        if len(columns) != 2 or not all(c.strip() for c in columns):
            raise VcfProblem(f"{path.name} line {number} isn't a sample and an accession")
        sample, accession = (c.strip() for c in columns)
        if sample in mapping:
            raise VcfProblem(f"{path.name} names sample {sample} more than once")
        mapping[sample] = accession
    return mapping


def check_accessions(client: Any, mapping: dict[str, str]) -> None:
    """Refuse a map naming an accession Bloom doesn't have."""
    from ..._postgrest import queried

    wanted = sorted(set(mapping.values()))
    found: set[str] = set()
    for start in range(0, len(wanted), LOOKUP_BATCH):
        names = wanted[start:start + LOOKUP_BATCH]
        rows = queried(
            "accessions",
            lambda names=names: client.table("accessions").select("name")
            .in_("name", names).execute().data,
        ) or []
        found.update(r["name"] for r in rows)
    unknown = [n for n in wanted if n not in found]
    if unknown:
        raise Unavailable(f"Bloom has no accession named {', '.join(unknown[:5])}"
                          f"{' …' if len(unknown) > 5 else ''}; nothing was started.")


def rows(samples: list[str], mapping: dict[str, str]) -> list[dict[str, str | None]]:
    """The set's sample rows; refuses a map naming a sample the set doesn't keep."""
    extra = sorted(set(mapping) - set(samples))
    if extra:
        raise VcfProblem(f"the accession map names samples the set doesn't keep: "
                         f"{', '.join(extra[:5])}")
    return [{"sample_name": s, "accession": mapping.get(s)} for s in samples]


def batches(samples: list[dict[str, str | None]]):
    for start in range(0, len(samples), SAMPLE_BATCH):
        yield samples[start:start + SAMPLE_BATCH]
