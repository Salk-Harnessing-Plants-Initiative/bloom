"""gene_sequence — one gene's genomic, CDS, protein or promoter sequence, on its own strand."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from bloom_mcp.contract import as_mcp_tool
from bloom_mcp.data_access import genome_files, genome_reads
from bloom_mcp.tools import _ports

from . import _genome
from ._common import fix_request, logs_call, reports_read_errors

MAX_GENOMIC_BASES = 50_000
MAX_TRANSCRIPTS = 20
NOTE = (
    "Sequences are on the gene's own strand, 5' to 3'. Coordinates are 1-based with both "
    "ends included. Say which genome version and build the answer came from."
)


class GeneSequenceParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    genome: str = Field(max_length=200, description=_genome.GENOME_HELP)
    gene: str = Field(
        max_length=200, description="The gene's id or name in this genome."
    )
    kind: Literal["genomic", "cds", "protein", "promoter"] = Field(
        default="protein",
        description="genomic: the gene's span; cds and protein: one per transcript; "
        "promoter: the bases before the gene's start, on its strand.",
    )
    promoter_length: int = Field(default=2000, ge=1, le=10_000)


class GeneOut(BaseModel):
    gene_id: str
    gene_name: str | None
    contig: str
    start: int
    end: int
    strand: str


class SequenceOut(BaseModel):
    id: str
    length: int
    sequence: str
    problems: list[str] = []


class GeneSequenceResult(BaseModel):
    source: _genome.Source
    gene: GeneOut | None = None
    kind: str
    sequences: list[SequenceOut] = []
    matches: list[GeneOut] = Field(
        default=[],
        description="Several genes matched: pick one by gene_id and ask again.",
    )
    notes: list[str] = []
    browser_url: str | None = None
    note: str = NOTE


@as_mcp_tool(input_model=GeneSequenceParams, output_model=GeneSequenceResult)
@logs_call
@reports_read_errors
@_genome.reports_genome_errors
def gene_sequence(params: GeneSequenceParams) -> GeneSequenceResult:
    """One gene's sequence from a Bloom genome: genomic (the gene's span), cds or protein
    (each transcript's, translated with the standard code, with any problem named), or
    promoter (promoter_length bases upstream). Finds the gene by id or name in the genome's
    browser build; several matches are listed for you to pick from."""
    opened = _genome.open_build(params.genome)
    found = genome_reads.find_genes(
        _ports.table_reader(), opened.build["id"], params.gene
    )
    result = GeneSequenceResult(source=opened.source, kind=params.kind)
    if not found:
        raise fix_request(
            f"No gene '{params.gene}' in {opened.version.label}.",
            "Search genome_browser_genes with contains on gene_id or gene_name.",
        )
    if len(found) > 1:
        result.matches = [_gene(row) for row in found]
        return result
    row = found[0]
    result.gene = _gene(row)
    result.browser_url = _genome.browser_link(opened.version, row["gene_id"])
    if params.kind != "genomic" and row["strand"] not in ("+", "-"):
        result.notes.append(
            "The gene's parts disagree on strand, so only its genomic span is given."
        )
        result.kind = "genomic"
    if result.kind == "genomic":
        _genomic(opened, row, result)
    elif result.kind == "promoter":
        _promoter(opened, row, params.promoter_length, result)
    else:
        _coding(opened, row, result.kind, result)
    return result


def _gene(row: dict[str, Any]) -> GeneOut:
    return GeneOut(
        gene_id=row["gene_id"],
        gene_name=row.get("gene_name"),
        contig=row["contig"],
        start=row["gene_start"],
        end=row["gene_end"],
        strand=row["strand"],
    )


def _genomic(
    opened: _genome.Opened, row: dict[str, Any], out: GeneSequenceResult
) -> None:
    span = row["gene_end"] - row["gene_start"] + 1
    if span > MAX_GENOMIC_BASES:
        raise fix_request(
            f"The gene spans {span:,} bases; at most {MAX_GENOMIC_BASES:,} are returned.",
            "Read parts of it with genome_region.",
        )
    bases = genome_files.sequence(
        opened.folder, row["contig"], row["gene_start"], row["gene_end"]
    )
    strand = "-" if row["strand"] == "-" else "+"
    out.sequences = [_seq(row["gene_id"], genome_files.stranded(bases, strand))]


def _coding(
    opened: _genome.Opened, row: dict[str, Any], kind: str, out: GeneSequenceResult
) -> None:
    contig, start, end = row["contig"], row["gene_start"], row["gene_end"]
    parts = genome_files.features(opened.folder, contig, start, end)
    transcripts = [t for t in genome_files.transcripts(parts, row["gene_id"]) if t.cds]
    if not transcripts:
        out.notes.append("This gene has no CDS lines in the genome's annotation.")
        return
    if len(transcripts) > MAX_TRANSCRIPTS:
        out.notes.append(
            f"Showing {MAX_TRANSCRIPTS} of {len(transcripts)} transcripts."
        )
    span = genome_files.sequence(opened.folder, contig, start, end)
    for transcript in transcripts[:MAX_TRANSCRIPTS]:
        joined = "".join(
            span[p.start - start : p.end - start + 1] for p in transcript.cds
        )
        cds = genome_files.stranded(joined, transcript.strand).upper()
        protein = genome_files.translate(cds)
        problems = genome_files.cds_problems(cds, protein)
        text = protein if kind == "protein" else cds
        out.sequences.append(_seq(transcript.id, text, problems))


def _promoter(
    opened: _genome.Opened, row: dict[str, Any], length: int, out: GeneSequenceResult
) -> None:
    contig_length = genome_files.contigs(opened.folder)[row["contig"]]
    if row["strand"] == "-":
        first, last = row["gene_end"] + 1, min(row["gene_end"] + length, contig_length)
    else:
        first, last = max(row["gene_start"] - length, 1), row["gene_start"] - 1
    if last < first:
        out.notes.append("The gene starts at the contig's end: there is no promoter.")
        return
    if last - first + 1 < length:
        out.notes.append(
            f"Clipped at the contig's end: {last - first + 1:,} of {length:,} bases."
        )
    bases = genome_files.sequence(opened.folder, row["contig"], first, last)
    strand = "-" if row["strand"] == "-" else "+"
    out.sequences = [
        _seq(
            f"{row['gene_id']} promoter {row['contig']}:{first}..{last}",
            genome_files.stranded(bases, strand),
        )
    ]


def _seq(name: str, text: str, problems: list[str] | None = None) -> SequenceOut:
    return SequenceOut(
        id=name, length=len(text), sequence=text, problems=problems or []
    )
