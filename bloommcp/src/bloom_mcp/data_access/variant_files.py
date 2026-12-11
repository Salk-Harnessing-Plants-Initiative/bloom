"""A variant set's VCF pieces: each fetched and checked against Bloom's record the first time
a region on one of its contigs is asked for, then read by region.

The pieces hold genotypes only (FORMAT is GT), as bloomctl genome variants upload writes them.
Coordinates are 1-based with both ends included.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pysam

from . import genome_cache
from .file_ports import FileReader

_PIECE = re.compile(r"^variants\.\d{4}\.vcf\.gz$")
_ALLELE = re.compile(r"\d+|\.")
_FIRST_SAMPLE = 9


@dataclass
class Site:
    contig: str
    position: int
    id: str | None
    ref: str
    alts: list[str]
    qual: str | None
    filter: str | None
    counts: list[int]
    missing: int
    genotypes: dict[str, str] = field(default_factory=dict)


@dataclass
class Region:
    sites: list[Site]
    total: int


def set_dir(set_id: int) -> Path:
    return genome_cache.cache_root() / f"variants-{int(set_id)}"


def contigs(files: dict[str, Any]) -> list[str]:
    """Every contig the set's pieces hold, in piece order."""
    seen: dict[str, None] = {}
    for name in _pieces(files):
        seen.update(dict.fromkeys(files[name]["contigs"]))
    return list(seen)


def ready_pieces(
    variant_set: dict[str, Any],
    contig: str,
    reader: FileReader,
    wait: float | None = None,
) -> list[Path]:
    """The set's pieces holding `contig`, fetched and checked if needed."""
    folder = set_dir(variant_set["id"])
    files = variant_set["files"]
    out = []
    for name in _pieces(files):
        if contig not in files[name]["contigs"]:
            continue
        names = (name, f"{name}.csi")
        genome_cache.prepare(
            folder / f"{name}.verified",
            _expected(variant_set, names),
            lambda n=names: _fetch(variant_set, reader, folder, n),
            f"variant set {variant_set['id']} ({variant_set['folder']}) {name}",
            wait,
        )
        out.append(folder / name)
    return out


def read_region(
    pieces: list[Path],
    contig: str,
    start: int,
    end: int,
    samples: list[str],
    max_sites: int,
) -> Region:
    """Sites overlapping the region, the first `max_sites` with allele counts and the named
    samples' genotypes; `total` counts them all."""
    sites: list[Site] = []
    total = 0
    for piece in pieces:
        tabix = pysam.TabixFile(str(piece), index=f"{piece}.csi")
        try:
            if contig not in tabix.contigs:
                continue
            columns = _sample_columns(tabix, samples)
            for line in tabix.fetch(contig, start - 1, end):
                total += 1
                if len(sites) < max_sites:
                    sites.append(_site(line, columns))
        finally:
            tabix.close()
    return Region(sites=sites, total=total)


def _pieces(files: dict[str, Any]) -> list[str]:
    return sorted(n for n in files if _PIECE.match(n))


def _fetch(
    variant_set: dict[str, Any],
    reader: FileReader,
    folder: Path,
    names: tuple[str, ...],
) -> None:
    files = variant_set["files"]
    genome_cache.check_room(sum(int(files[n]["bytes"]) for n in names))
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        data = reader.download(genome_cache.BUCKET, f"{variant_set['folder']}/{name}")
        genome_cache.write(folder / name, genome_cache.checked(data, files[name], name))
    marker = folder / f"{names[0]}.verified"
    genome_cache.write(marker, json.dumps(_expected(variant_set, names)).encode())


def _expected(variant_set: dict[str, Any], names: tuple[str, ...]) -> dict[str, Any]:
    """What a piece's marker holds once the piece and its index are checked."""
    files = variant_set["files"]
    return {
        "set_id": variant_set["id"],
        "folder": variant_set["folder"],
        "files": {
            n: {"sha256": files[n]["sha256"], "bytes": int(files[n]["bytes"])}
            for n in names
        },
    }


def _sample_columns(tabix: pysam.TabixFile, samples: list[str]) -> dict[str, int]:
    header = [line for line in tabix.header if line.startswith("#CHROM")]
    names = header[-1].split("\t")[_FIRST_SAMPLE:] if header else []
    position = {name: _FIRST_SAMPLE + i for i, name in enumerate(names)}
    return {s: position[s] for s in samples if s in position}


def _site(line: str, columns: dict[str, int]) -> Site:
    parts = line.split("\t")
    alts = [] if parts[4] == "." else parts[4].split(",")
    tally = Counter(_ALLELE.findall("\t".join(parts[_FIRST_SAMPLE:])))
    return Site(
        contig=parts[0],
        position=int(parts[1]),
        id=None if parts[2] == "." else parts[2],
        ref=parts[3],
        alts=alts,
        qual=None if parts[5] == "." else parts[5],
        filter=None if parts[6] == "." else parts[6],
        counts=[tally.get(str(i), 0) for i in range(len(alts) + 1)],
        missing=tally.get(".", 0),
        genotypes={s: parts[c] for s, c in columns.items()},
    )
