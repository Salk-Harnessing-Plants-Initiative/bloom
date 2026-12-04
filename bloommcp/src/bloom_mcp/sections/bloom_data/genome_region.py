"""genome_region — a genome's sequence and annotated features in a region, or its contigs."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from bloom_mcp.contract import as_mcp_tool
from bloom_mcp.data_access import genome_files

from . import _genome
from ._common import fix_request, logs_call, reports_read_errors

MAX_SEQUENCE_BASES = 50_000
MAX_FEATURE_SPAN = 1_000_000
MAX_FEATURES = 500
MAX_CONTIGS = 500
NOTE = (
    "Coordinates are 1-based with both ends included. Sequence is the + strand as stored "
    "(lower case, if any, is soft-masked repeat). Say which genome version and build the "
    "answer came from."
)


class GenomeRegionParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    genome: str = Field(max_length=200, description=_genome.GENOME_HELP)
    contig: str | None = Field(
        default=None,
        max_length=200,
        description="Contig (chromosome) name; leave out to list the genome's contigs.",
    )
    start: int | None = Field(default=None, ge=1)
    end: int | None = Field(default=None, ge=1)
    with_sequence: bool = Field(
        default=True,
        description=f"Include the DNA sequence (at most {MAX_SEQUENCE_BASES:,} bases); "
        f"false allows a region up to {MAX_FEATURE_SPAN:,} bases for features only.",
    )


class Contig(BaseModel):
    name: str
    length: int


class FeatureOut(BaseModel):
    type: str
    start: int
    end: int
    strand: str
    id: str | None
    parent: str | None
    name: str | None


class GenomeRegionResult(BaseModel):
    source: _genome.Source
    contigs: list[Contig] | None = None
    contig_count: int | None = None
    gene_count: int | None = None
    region: str | None = None
    sequence: str | None = None
    features: list[FeatureOut] = []
    features_total: int = 0
    browser_url: str | None = None
    note: str = NOTE


@as_mcp_tool(input_model=GenomeRegionParams, output_model=GenomeRegionResult)
@logs_call
@reports_read_errors
def genome_region(params: GenomeRegionParams) -> GenomeRegionResult:
    """Read a region of a Bloom genome: its DNA sequence and the genes, transcripts, exons
    and CDS overlapping it, from the genome's browser build. Without a contig, lists the
    genome's contigs and lengths. For one gene's sequence, CDS, protein or promoter use
    gene_sequence; to find where a gene is, query genome_browser_genes."""
    _check_params(params)
    opened = _genome.open_build(params.genome)
    lengths = genome_files.contigs(opened.folder)
    if params.contig is None:
        return GenomeRegionResult(
            source=opened.source,
            contigs=[Contig(name=n, length=v) for n, v in lengths.items()][
                :MAX_CONTIGS
            ],
            contig_count=len(lengths),
            gene_count=opened.build.get("gene_count"),
        )
    contig, start, end = params.contig, params.start or 1, params.end or 1
    _check_region(
        opened.version.label, lengths, contig, start, end, params.with_sequence
    )
    found = genome_files.features(opened.folder, contig, start, end)
    loc = _genome.region_loc(contig, start, end)
    return GenomeRegionResult(
        source=opened.source,
        region=loc,
        sequence=(
            genome_files.sequence(opened.folder, contig, start, end)
            if params.with_sequence
            else None
        ),
        features=[
            FeatureOut(
                type=f.type,
                start=f.start,
                end=f.end,
                strand=f.strand,
                id=f.id,
                parent=f.parent,
                name=f.name,
            )
            for f in found[:MAX_FEATURES]
        ],
        features_total=len(found),
        browser_url=_genome.browser_link(opened.version, loc),
    )


def _check_params(params: GenomeRegionParams) -> None:
    has_start, has_end = params.start is not None, params.end is not None
    if params.contig is None and (has_start or has_end):
        raise fix_request(
            "start and end need a contig.",
            "Give contig, start and end, or none of them to list the contigs.",
        )
    if params.contig is not None and not (has_start and has_end):
        raise fix_request(
            "Give start and end with contig.", "Ask again with all three."
        )
    if has_start and has_end and params.end < params.start:
        raise fix_request(
            f"end {params.end:,} is before start {params.start:,}.",
            "Give start before end; both are 1-based and included.",
        )


def _check_region(
    label: str,
    lengths: dict[str, int],
    contig: str,
    start: int,
    end: int,
    with_sequence: bool,
) -> None:
    if contig not in lengths:
        names = ", ".join(list(lengths)[:50])
        raise fix_request(
            f"'{contig}' is not a contig of {label}.",
            f"Use one of: {names}" + (" …" if len(lengths) > 50 else "") + ".",
        )
    if end > lengths[contig]:
        raise fix_request(
            f"{contig} of {label} is {lengths[contig]:,} bases long; end {end:,} is "
            "past it.",
            "Give an end within the contig.",
        )
    span = end - start + 1
    if with_sequence and span > MAX_SEQUENCE_BASES:
        raise fix_request(
            f"A region with sequence can be at most {MAX_SEQUENCE_BASES:,} bases; this "
            f"one is {span:,}.",
            "Ask for a smaller region, or set with_sequence to false for features only.",
        )
    if span > MAX_FEATURE_SPAN:
        raise fix_request(
            f"A region can be at most {MAX_FEATURE_SPAN:,} bases; this one is {span:,}.",
            "Ask for a smaller region.",
        )
