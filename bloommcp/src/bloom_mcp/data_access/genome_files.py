"""Reading a cached browser build: sequence by region from the FASTA, features from the GFF3.

Coordinates are 1-based with both ends included, as genome_browser_genes and the browser use.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import pysam

from .genome_cache import ROLES

_COMPLEMENT = str.maketrans("ACGTRYKMBDHVNacgtrykmbdhvn", "TGCAYRMKVHDBNtgcayrmkvhdbn")
_BASES = "TCAG"
_AMINO = "FFLLSSSSYY**CC*WLLLLPPPPHHQQRRRRIIIMTTTTNNKKSSRRVVVVAAAADDEEGGGG"
CODONS = {
    a + b + c: _AMINO[16 * i + 4 * j + k]
    for i, a in enumerate(_BASES)
    for j, b in enumerate(_BASES)
    for k, c in enumerate(_BASES)
}


@dataclass
class Feature:
    type: str
    start: int
    end: int
    strand: str
    id: str | None
    parent: str | None
    name: str | None
    phase: str


@dataclass
class Transcript:
    id: str
    strand: str
    cds: list[Feature] = field(default_factory=list)


def contigs(folder: Path) -> dict[str, int]:
    """Each contig's length, in FASTA order."""
    lengths: dict[str, int] = {}
    for line in (folder / ROLES["fasta_fai"]).read_text().splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            lengths[parts[0]] = int(parts[1])
    return lengths


def sequence(folder: Path, contig: str, start: int, end: int) -> str:
    fasta = pysam.FastaFile(
        str(folder / ROLES["fasta"]),
        filepath_index=str(folder / ROLES["fasta_fai"]),
        filepath_index_compressed=str(folder / ROLES["fasta_gzi"]),
    )
    try:
        return fasta.fetch(contig, start - 1, end)
    finally:
        fasta.close()


def features(folder: Path, contig: str, start: int, end: int) -> list[Feature]:
    """Every GFF3 line overlapping the region, in file (position) order."""
    tabix = pysam.TabixFile(
        str(folder / ROLES["gff3"]), index=str(folder / ROLES["gff3_tbi"])
    )
    try:
        if contig not in tabix.contigs:
            return []
        return [_feature(line) for line in tabix.fetch(contig, start - 1, end)]
    finally:
        tabix.close()


def _feature(line: str) -> Feature:
    cols = line.split("\t")
    attrs = {}
    for part in cols[8].split(";") if len(cols) > 8 else []:
        key, _, value = part.partition("=")
        attrs[key] = unquote(value)
    return Feature(
        type=cols[2],
        start=int(cols[3]),
        end=int(cols[4]),
        strand=cols[6],
        id=attrs.get("ID"),
        parent=attrs.get("Parent"),
        name=attrs.get("Name") or attrs.get("gene_name"),
        phase=cols[7],
    )


def transcripts(parts: list[Feature], gene_id: str) -> list[Transcript]:
    """The gene's transcripts with their coding parts in position order (join, then turn
    the whole for a - strand transcript). A stop_codon line not inside a CDS line is added,
    as Ensembl and NCBI GTFs keep the stop out of the CDS."""
    gene = f"gene:{gene_id}"
    found = {
        f.id: Transcript(id=f.id.removeprefix("transcript:"), strand=f.strand)
        for f in parts
        if f.type == "transcript" and f.parent == gene and f.id
    }
    for f in parts:
        if f.type == "CDS" and f.parent in found:
            found[f.parent].cds.append(f)
    for f in parts:
        if f.type == "stop_codon" and f.parent in found:
            coding = found[f.parent].cds
            if coding and not any(
                c.start <= f.start and f.end <= c.end for c in coding
            ):
                coding.append(f)
    for transcript in found.values():
        transcript.cds.sort(key=lambda f: f.start)
    return sorted(found.values(), key=lambda t: t.id)


def one_strand(transcript: Transcript) -> bool:
    """Whether the transcript and all its coding parts lie on one strand, + or -; a
    trans-spliced transcript's don't, and joining them would give a false sequence."""
    return transcript.strand in ("+", "-") and all(
        f.strand == transcript.strand for f in transcript.cds
    )


def start_phase(transcript: Transcript) -> int:
    """Bases to skip before the first whole codon: the phase of the 5'-most CDS part (the
    highest one on the - strand); 0 when it gives none."""
    if not transcript.cds:
        return 0
    first = transcript.cds[-1] if transcript.strand == "-" else transcript.cds[0]
    return int(first.phase) if first.phase in ("1", "2") else 0


def reverse_complement(bases: str) -> str:
    return bases.translate(_COMPLEMENT)[::-1]


def stranded(bases: str, strand: str) -> str:
    return reverse_complement(bases) if strand == "-" else bases


def translate(cds: str) -> str:
    """The protein a CDS codes for; `X` for a codon with an unknown base."""
    cds = cds.upper()
    return "".join(CODONS.get(cds[i : i + 3], "X") for i in range(0, len(cds) - 2, 3))


def cds_problems(cds: str, protein: str) -> list[str]:
    problems = []
    if len(cds) % 3:
        problems.append(f"CDS length {len(cds)} is not a multiple of 3")
    if not cds.upper().startswith("ATG"):
        problems.append("does not start with ATG")
    unknown = protein.count("X")
    if unknown:
        problems.append(
            f"has {unknown} codon{'s' if unknown > 1 else ''} with an unknown base (X)"
        )
    if "*" in protein.rstrip("*"):
        problems.append("has an internal stop codon")
    if not protein.endswith("*"):
        problems.append("does not end with a stop codon")
    return problems


@dataclass
class Coding:
    """One transcript's CDS as annotated, and its protein from the first whole codon.
    `joined` is False for a transcript whose parts lie on two strands: no sequence then.
    """

    transcript: str
    joined: bool
    cds: str = ""
    phase: int = 0
    protein: str = ""
    problems: list[str] = field(default_factory=list)


def codings(folder: Path, gene: dict[str, Any]) -> list[Coding]:
    """Each of the gene's transcripts that has CDS lines, in id order."""
    contig, start, end = gene["contig"], gene["gene_start"], gene["gene_end"]
    parts = features(folder, contig, start, end)
    found = [t for t in transcripts(parts, gene["gene_id"]) if t.cds]
    if not found:
        return []
    span = sequence(folder, contig, start, end)
    out = []
    for transcript in found:
        if not one_strand(transcript):
            out.append(Coding(transcript.id, joined=False))
            continue
        joined = "".join(
            span[p.start - start : p.end - start + 1] for p in transcript.cds
        )
        phase = start_phase(transcript)
        cds = stranded(joined, transcript.strand).upper()
        protein = translate(cds[phase:])
        problems = cds_problems(cds[phase:], protein)
        if phase:
            problems.insert(
                0,
                f"starts mid-codon (phase {phase}): the protein is read from base "
                f"{phase + 1}; the gene model is likely partial",
            )
        out.append(Coding(transcript.id, True, cds, phase, protein, problems))
    return out
