"""gene_annotation — genes' GO, KEGG and MapMan terms from a genome's annotation builds."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from bloom_mcp.contract import as_mcp_tool
from bloom_mcp.data_access import genome_reads, json_files
from bloom_mcp.data_access.gene_reads import stem
from bloom_mcp.tools import _ports

from . import _genome
from ._common import logs_call, reports_read_errors
from .read_json import reports_json_errors

MAX_GENES = 50
NOTE = (
    "Terms come from Bloom's annotation builds of this genome version (eggNOG-mapper, TAIR "
    "GO or Mercator4); GO terms include their ancestors. Name the source and build when "
    "you use them."
)


class GeneAnnotationParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    genome: str = Field(max_length=200, description=_genome.GENOME_HELP)
    genes: list[str] = Field(
        min_length=1,
        max_length=MAX_GENES,
        description="Gene ids as the genome names them (a transcript number is trimmed).",
    )


class Term(BaseModel):
    id: str
    name: str | None


class GeneTerms(BaseModel):
    gene: str
    source: str
    build: int
    name: str | None = None
    description: str | None = None
    terms_by_kind: dict[str, list[Term]] = {}
    kegg_orthologs: list[str] = []


class Build(BaseModel):
    source: str
    build: int
    id: int
    genes_annotated: int | None


class GeneAnnotationResult(BaseModel):
    genome: str
    builds: list[Build]
    annotations: list[GeneTerms]
    not_annotated: list[str] = Field(
        default=[], description="Genes no build gives a term to."
    )
    note: str = NOTE


@as_mcp_tool(input_model=GeneAnnotationParams, output_model=GeneAnnotationResult)
@logs_call
@reports_read_errors
@reports_json_errors
def gene_annotation(params: GeneAnnotationParams) -> GeneAnnotationResult:
    """GO, KEGG and MapMan terms, with names, for up to 50 genes of a Bloom genome version,
    from each of its ready annotation builds (the newest per source), with each gene's
    name and description where the build has them."""
    version = _genome.find_version(params.genome)
    builds = genome_reads.annotation_builds(_ports.table_reader(), version)
    result = GeneAnnotationResult(
        genome=version.label,
        builds=[
            Build(
                source=b["source"],
                build=b["build"],
                id=b["id"],
                genes_annotated=b.get("gene_count"),
            )
            for b in builds
        ],
        annotations=[],
    )
    if not builds:
        result.note = f"{version.label} has no ready annotation build yet. " + NOTE
        result.not_annotated = list(dict.fromkeys(params.genes))
        return result
    covered: set[str] = set()
    for build in builds:
        document = json_files.load(
            "genome_annotation_builds", build, _ports.file_reader()
        )
        genes = document.get("genes", {})
        by_lower = {key.lower(): key for key in genes}
        for gene in dict.fromkeys(params.genes):
            found = _entry(genes, by_lower, gene)
            if found is not None:
                covered.add(gene)
                result.annotations.append(
                    _terms(gene, build, found, document.get("terms", {}))
                )
    result.not_annotated = [g for g in dict.fromkeys(params.genes) if g not in covered]
    return result


def _entry(
    genes: dict[str, Any], by_lower: dict[str, str], gene: str
) -> dict[str, Any] | None:
    """The gene's entry: as given, or without a transcript number, ignoring case."""
    for key in dict.fromkeys([gene.lower(), stem(gene).lower()]):
        if key in by_lower:
            return genes[by_lower[key]]
    return None


def _terms(
    gene: str, build: dict[str, Any], info: dict[str, Any], terms: dict[str, Any]
) -> GeneTerms:
    grouped: dict[str, list[Term]] = {}
    for term_id in info.get("terms", []):
        term = terms.get(term_id, {})
        grouped.setdefault(term.get("kind") or "other", []).append(
            Term(id=term_id, name=term.get("name"))
        )
    return GeneTerms(
        gene=gene,
        source=build["source"],
        build=build["build"],
        name=info.get("name"),
        description=info.get("description"),
        terms_by_kind=grouped,
        kegg_orthologs=info.get("kos", []),
    )
