"""gene_annotation — genes' GO, KEGG and MapMan terms from a genome's annotation builds."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from bloom_mcp.contract import as_mcp_tool
from bloom_mcp.data_access import genome_reads, json_files
from bloom_mcp.data_access.genome_reads import GeneMatch, Version
from bloom_mcp.tools import _ports

from . import _genome, _orthologs
from ._common import logs_call, reports_read_errors
from .read_json import reports_json_errors

MAX_GENES = 50
PER_GENE = "terms are recorded per gene."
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
        description="Gene ids or names as the genome has them; a transcript id "
        "(e.g. Chr1_g000010.t1) gives its gene's terms.",
    )


class Term(BaseModel):
    id: str
    name: str | None


class GeneTerms(BaseModel):
    asked: str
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
    no_terms: list[str] = Field(
        default=[], description="Genes in this genome that no build gives a term to."
    )
    not_in_genome: list[str] = Field(
        default=[],
        description="Names that are no gene of this genome version: a typo, or a gene "
        "of another genome.",
    )
    notes: list[str] = []
    orthologs: dict[str, _orthologs.OrthologsOut] = Field(
        default={}, description="Each gene's orthogroup and its genes by species."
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
    asked = list(dict.fromkeys(g.strip() for g in params.genes))
    if not builds:
        result.note = f"{version.label} has no ready annotation build yet. " + NOTE
        result.no_terms = asked
        return result
    files = [
        _File(
            build,
            json_files.load("genome_annotation_builds", build, _ports.file_reader()),
        )
        for build in builds
    ]
    genes = _GeneList(version)
    resolved: list[str] = []
    for name in asked:
        gene, note = _resolve(name, files, genes)
        if note:
            result.notes.append(note)
        if gene is None:
            continue
        resolved.append(next((f.key(gene) for f in files if f.key(gene)), gene))
        entries = [(f, f.entry(gene)) for f in files]
        found = [(f, entry) for f, entry in entries if entry is not None]
        if not found:
            result.no_terms.append(name)
        for f, entry in found:
            result.annotations.append(_terms(name, gene, f, entry))
    result.not_in_genome = [n for n in asked if n in genes.missing]
    if resolved:
        lines = _orthologs.ortholog_lines(resolved)
        if lines is None:
            result.notes.append(_orthologs.UNREAD)
        else:
            result.orthologs = lines
    if genes.unchecked:
        result.no_terms += genes.unchecked
        result.notes.append(
            f"{version.label} has no genome browser build, so genes without terms "
            "couldn't be checked against its gene list."
        )
    return result


class _File:
    """One annotation build's file, with its gene ids by lower case."""

    def __init__(self, build: dict[str, Any], document: dict[str, Any]) -> None:
        self.build = build
        self.genes: dict[str, Any] = document.get("genes", {})
        self.terms: dict[str, Any] = document.get("terms", {})
        self.by_lower = {key.lower(): key for key in self.genes}

    def key(self, name: str) -> str | None:
        return self.by_lower.get(name.lower())

    def entry(self, gene: str) -> dict[str, Any] | None:
        key = self.key(gene)
        return self.genes[key] if key is not None else None


class _GeneList:
    """The genome's genes from its browser build, read only for names no file has."""

    def __init__(self, version: Version) -> None:
        self.version = version
        self.build: dict[str, Any] | None = None
        self.read = False
        self.missing: set[str] = set()
        self.unchecked: list[str] = []

    def find(self, name: str) -> GeneMatch | None:
        if not self.read:
            self.build = genome_reads.browser_build(_ports.table_reader(), self.version)
            self.read = True
        if self.build is None:
            self.unchecked.append(name)
            return None
        match = genome_reads.find_genes(_ports.table_reader(), self.build["id"], name)
        if not match.rows:
            self.missing.add(name)
        return match


def _resolve(
    name: str, files: list[_File], genes: _GeneList
) -> tuple[str | None, str | None]:
    """The gene id `name` stands for, and a note when it isn't that id; (None, note) when
    it stands for none, or several."""
    if any(f.key(name) for f in files):
        return name, None
    gene = genome_reads.transcript_gene(name)
    if gene is not None and any(f.key(gene) for f in files):
        transcript = GeneMatch(asked=name, rows=[{"gene_id": gene}], transcript=name)
        return gene, f"{transcript.note(genes.version.label)}; {PER_GENE}"
    match = genes.find(name)
    if match is None or not match.rows:
        return None, None
    if len(match.rows) > 1:
        ids = ", ".join(r["gene_id"] for r in match.rows)
        return None, f"'{name}' names several genes ({ids}); ask by gene id."
    note = match.note(genes.version.label)
    if note and match.transcript:
        note += f"; {PER_GENE}"
    return match.rows[0]["gene_id"], note


def _terms(name: str, gene: str, f: _File, info: dict[str, Any]) -> GeneTerms:
    grouped: dict[str, list[Term]] = {}
    for term_id in info.get("terms", []):
        term = f.terms.get(term_id, {})
        grouped.setdefault(term.get("kind") or "other", []).append(
            Term(id=term_id, name=term.get("name"))
        )
    return GeneTerms(
        asked=name,
        gene=f.key(gene) or gene,
        source=f.build["source"],
        build=f.build["build"],
        name=info.get("name"),
        description=info.get("description"),
        terms_by_kind=grouped,
        kegg_orthologs=info.get("kos", []),
    )
