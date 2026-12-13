"""genome_variants — a genome's genetic variants (from a loaded VCF) in a region or gene."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from bloom_mcp.contract import as_mcp_tool
from bloom_mcp.contract.errors import BloomMCPError
from bloom_mcp.data_access import genome_reads, variant_files
from bloom_mcp.data_access import genome_variants as variant_rows
from bloom_mcp.data_access.genome_reads import Version
from bloom_mcp.tools import _ports

from . import _genome
from ._common import fix_request, logs_call, reports_read_errors

MAX_SPAN = 100_000
MAX_VARIANTS = 500
MAX_SAMPLES = 50
MAX_FLANK = 20_000
MAX_LISTED_CONTIGS = 50
NOTE = (
    "Positions are 1-based. allele_counts are over every sample's called alleles, REF "
    "first; alt_frequencies are each ALT's share of them. Say which variant set the "
    "answer came from, cite it when a citation or DOI is given, and say which sites its "
    "filters left out."
)


class GenomeVariantsParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    genome: str = Field(max_length=200, description=_genome.GENOME_HELP)
    contig: str | None = Field(
        default=None, max_length=200, description="With start and end, for a region."
    )
    start: int | None = Field(default=None, ge=1)
    end: int | None = Field(default=None, ge=1)
    gene: str | None = Field(
        default=None,
        max_length=200,
        description="A gene id or name in this genome, instead of a region.",
    )
    flank: int = Field(
        default=2000,
        ge=0,
        le=MAX_FLANK,
        description="Bases added on each side of the gene.",
    )
    variant_set: str | None = Field(
        default=None,
        max_length=200,
        description="The variant set's name; leave out for the version's newest.",
    )
    samples: list[str] = Field(
        default=[],
        max_length=MAX_SAMPLES,
        description="Sample or accession names whose genotype at each variant to give.",
    )


class VariantSetOut(BaseModel):
    id: int
    set_number: int
    name: str
    description: str | None
    citation: str | None
    doi: str | None
    source_url: str | None
    filters: dict[str, Any] | None
    sample_count: int
    variant_count: int


class SampleOut(BaseModel):
    sample: str
    accession: str | None


class VariantOut(BaseModel):
    position: int
    id: str | None
    ref: str
    alts: list[str]
    qual: str | None
    filter: str | None
    allele_counts: list[int]
    alt_frequencies: list[float]
    missing_alleles: int
    genotypes: dict[str, str] | None = None


class GenomeVariantsResult(BaseModel):
    genome: str
    variant_set: VariantSetOut
    other_sets: list[str] = []
    filters_note: str
    region: str
    gene: str | None = None
    variants: list[VariantOut] = []
    variants_total: int = 0
    samples: list[SampleOut] = []
    unmatched_samples: list[str] = []
    notes: list[str] = []
    browser_url: str | None = None
    note: str = NOTE


@as_mcp_tool(input_model=GenomeVariantsParams, output_model=GenomeVariantsResult)
@logs_call
@reports_read_errors
def genome_variants(params: GenomeVariantsParams) -> GenomeVariantsResult:
    """Genetic variants (SNPs and indels from a VCF loaded into Bloom) of a genome version in
    a region (at most 100 kb) or a gene with flanks: each variant's position, alleles and
    allele frequencies across the set's samples, and for named samples or accessions (at
    most 50) their genotypes. Names the variant set, its source and the filters it was
    loaded with; genome_variant_sets lists the sets."""
    _check_params(params)
    reader = _ports.table_reader()
    version = _genome.find_version(params.genome)
    chosen, others = _pick_set(version, params.variant_set)
    notes: list[str] = []
    if params.gene is not None:
        contig, start, end, gene = _gene_region(version, params.gene, params.flank)
    else:
        contig, start, end, gene = params.contig, params.start, params.end, None
    _check_region(version, chosen, contig, start, end)
    picked = variant_rows.find_samples(reader, chosen["id"], params.samples)
    samples = picked.samples[:MAX_SAMPLES]
    if len(picked.samples) > MAX_SAMPLES:
        notes.append(
            f"The names asked for are {len(picked.samples)} samples; genotypes are "
            f"given for the first {MAX_SAMPLES}."
        )
    with _genome.cache_errors(f"{version.label} variant set {chosen['name']}"):
        pieces = variant_files.ready_pieces(chosen, contig, _ports.file_reader())
    found = variant_files.read_region(
        pieces, contig, start, end, [s.name for s in samples], MAX_VARIANTS
    )
    if found.total > MAX_VARIANTS:
        notes.append(
            f"Showing the first {MAX_VARIANTS} of {found.total:,} variants; ask for a "
            "smaller region for the rest."
        )
    loc = _genome.region_loc(contig, start, end)
    return GenomeVariantsResult(
        genome=version.label,
        variant_set=_set_out(chosen),
        other_sets=[s["name"] for s in others],
        filters_note=filters_note(chosen.get("filters")),
        region=loc,
        gene=gene,
        variants=[_variant(s, bool(samples)) for s in found.sites],
        variants_total=found.total,
        samples=[SampleOut(sample=s.name, accession=s.accession) for s in samples],
        unmatched_samples=picked.unmatched,
        notes=notes,
        browser_url=_genome.browser_link(version, loc),
    )


def filters_note(filters: dict[str, Any] | None) -> str:
    """What the set's upload filters left out, in words."""
    if not filters:
        return "The set records no filters."
    left_out = []
    if filters.get("pass_only"):
        left_out.append("sites that failed the VCF's FILTER")
    if (maf := filters.get("min_maf")) and maf > 0:
        left_out.append(f"sites whose minor allele frequency is below {maf:g}")
    if (missing := filters.get("max_missing")) is not None and missing < 1:
        left_out.append(f"sites with more than {missing:.0%} of genotypes missing")
    kept = "Genotypes only. " if filters.get("genotypes") == "GT only" else ""
    if not left_out:
        return kept + "Every site in the VCF was kept."
    return kept + "Left out at upload: " + "; ".join(left_out) + "."


def _check_params(params: GenomeVariantsParams) -> None:
    region = [params.contig, params.start, params.end]
    if params.gene is not None:
        if any(v is not None for v in region):
            raise fix_request(
                "Give a gene or a region, not both.", "Ask again with one of them."
            )
        return
    if any(v is None for v in region):
        raise fix_request(
            "Give contig, start and end, or a gene.", "Ask again with all three."
        )
    if params.end < params.start:
        raise fix_request(
            f"end {params.end:,} is before start {params.start:,}.",
            "Give start before end; both are 1-based and included.",
        )


def _pick_set(
    version: Version, name: str | None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    sets = variant_rows.ready_sets(_ports.table_reader(), version)
    if not sets:
        raise BloomMCPError(
            code="tool_error",
            message=f"{version.label} has no variant set in Bloom yet.",
            remedy="Tell the user; the Bloom team can load a VCF with bloomctl genome "
            "variants upload.",
        )
    if name is None:
        return sets[0], sets[1:]
    for s in sets:
        if s["name"].lower() == name.strip().lower():
            return s, [o for o in sets if o is not s]
    raise fix_request(
        f"{version.label} has no ready variant set named '{name}'.",
        "Use one of: " + ", ".join(s["name"] for s in sets) + ".",
    )


def _gene_region(version: Version, name: str, flank: int) -> tuple[str, int, int, str]:
    reader = _ports.table_reader()
    build = genome_reads.browser_build(reader, version)
    if build is None:
        raise fix_request(
            f"{version.label} has no genome browser build, so genes can't be placed.",
            "Give contig, start and end instead.",
        )
    match = genome_reads.find_genes(reader, build["id"], name)
    if not match.rows:
        raise fix_request(
            f"No gene '{name}' in {version.label}.",
            "Search genome_browser_genes with contains on gene_id or gene_name.",
        )
    if len(match.rows) > 1:
        raise fix_request(
            f"'{name}' matches several genes in {version.label}: "
            + ", ".join(r["gene_id"] for r in match.rows)
            + ".",
            "Ask again with one gene_id.",
        )
    row = match.rows[0]
    start = max(1, row["gene_start"] - flank)
    return row["contig"], start, row["gene_end"] + flank, row["gene_id"]


def _check_region(
    version: Version,
    chosen: dict[str, Any],
    contig: str,
    start: int,
    end: int,
) -> None:
    held = variant_files.contigs(chosen["files"])
    if contig not in held:
        listed = ", ".join(held[:MAX_LISTED_CONTIGS])
        more = " …" if len(held) > MAX_LISTED_CONTIGS else ""
        raise fix_request(
            f"Variant set {chosen['name']} of {version.label} has no variants on "
            f"'{contig}'.",
            f"Its contigs are: {listed}{more}.",
        )
    span = end - start + 1
    if span > MAX_SPAN:
        raise fix_request(
            f"A region can be at most {MAX_SPAN:,} bases; this one is {span:,}.",
            "Ask for a smaller region, or a smaller flank.",
        )


def _set_out(row: dict[str, Any]) -> VariantSetOut:
    return VariantSetOut(
        id=row["id"],
        set_number=row["set_number"],
        name=row["name"],
        description=row.get("description"),
        citation=row.get("citation"),
        doi=row.get("doi"),
        source_url=row.get("source_url"),
        filters=row.get("filters"),
        sample_count=row["sample_count"],
        variant_count=row["variant_count"],
    )


def _variant(site: variant_files.Site, with_genotypes: bool) -> VariantOut:
    called = sum(site.counts)
    return VariantOut(
        position=site.position,
        id=site.id,
        ref=site.ref,
        alts=site.alts,
        qual=site.qual,
        filter=site.filter,
        allele_counts=site.counts,
        alt_frequencies=[
            round(c / called, 4) if called else 0.0 for c in site.counts[1:]
        ],
        missing_alleles=site.missing,
        genotypes=site.genotypes if with_genotypes else None,
    )
