"""gene_orthologs — a gene's orthologs placed in Bloom's genomes, with protein identity."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from bloom_mcp.contract import as_mcp_tool
from bloom_mcp.data_access import genome_cache, genome_files, genome_orthologs
from bloom_mcp.data_access import genome_reads
from bloom_mcp.data_access.genome_orthologs import Placed
from bloom_mcp.tools import _ports

from . import _genome
from ._common import fix_request, logs_call, reports_read_errors

MAX_ALIGNED = 50
MAX_PROTEIN_LENGTH = 5_000
# Alignment work per call (query length x target length, summed): the aligner holds the
# GIL, so this bounds how long one call can stall the server (~1 s).
MAX_ALIGN_CELLS = 100_000_000
MAX_GENOMES = 20
# Most a call waits, in all, for other genomes' files before placing without identity.
OTHER_GENOMES_WAIT_SECONDS = 10.0
NOTE = (
    "Orthogroups come from Bloom's genes table (genes.ortho_group); a group also holds the "
    "query's paralogs. Each gene's longest protein is aligned end to end with the query's "
    "(global, BLOSUM62, gap open -10, extend -0.5). identity = identical / aligned residue "
    "pairs, gaps not counted, so it reads higher than BLAST's; query_coverage and "
    "target_coverage = aligned residues / that protein's length. Unrelated proteins of "
    "similar length still score about 0.3 identity, so read identity with both coverages. "
    "Coordinates are 1-based with both ends included. Name the genome versions you use."
)


class GeneOrthologsParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    genome: str = Field(max_length=200, description=_genome.GENOME_HELP)
    gene: str = Field(
        max_length=200, description="The query gene's id or name in this genome."
    )
    genomes: list[str] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_GENOMES,
        description="Only place orthologs in these genome versions (as `genome`); "
        "leave out for every genome with a browser build.",
    )


class QueryGene(BaseModel):
    genome: str
    gene_id: str
    gene_name: str | None
    contig: str
    start: int
    end: int
    strand: str
    protein_length: int | None


class PlacedGene(BaseModel):
    genome: str
    gene_id: str
    gene_name: str | None
    listed_as: str = Field(description="The gene's id in the genes table.")
    contig: str
    start: int
    end: int
    strand: str
    protein_length: int | None = None
    identity: float | None = Field(
        default=None,
        description="Identical / aligned residue pairs, gaps not counted.",
    )
    query_coverage: float | None = Field(
        default=None, description="Aligned residues / the query protein's length."
    )
    target_coverage: float | None = Field(
        default=None, description="Aligned residues / this gene's protein length."
    )
    browser_url: str | None = None


class GeneOrthologsResult(BaseModel):
    query: QueryGene
    ortho_group: str | None = None
    genes: int = 0
    complete: bool = True
    genomes_searched: list[str] = []
    placed: list[PlacedGene] = []
    in_other_genomes: dict[str, list[str]] = Field(
        default={},
        description="Orthologs in Bloom genomes left out by `genomes`, by genome version.",
    )
    not_placed: dict[str, list[str]] = Field(
        default={}, description="Orthologs in no Bloom genome, by species."
    )
    notes: list[str] = []
    note: str = NOTE


@as_mcp_tool(input_model=GeneOrthologsParams, output_model=GeneOrthologsResult)
@logs_call
@reports_read_errors
def gene_orthologs(params: GeneOrthologsParams) -> GeneOrthologsResult:
    """A gene's orthologs (its orthogroup in Bloom) placed in each Bloom genome with a
    browser build: gene id, position and browser link, and protein identity and coverage
    against the query gene's protein. Orthologs in no Bloom genome are listed by species.
    """
    reader = _ports.table_reader()
    opened = _genome.open_build(params.genome)
    label = opened.version.label
    row = _query_row(reader, opened, params.gene)
    query_protein = _longest_protein(opened.folder, row)
    result = GeneOrthologsResult(query=_query(label, row, query_protein))
    gene_id = row["gene_id"]
    found = genome_orthologs.genes_rows(reader, [gene_id]).get(gene_id) or {}
    if not found.get("ortho_group"):
        result.notes.append(f"No orthogroup is recorded in Bloom for {gene_id}.")
        return result
    group = genome_orthologs.orthogroups(reader, [found["ortho_group"]])[
        found["ortho_group"]
    ]
    result.ortho_group, result.genes = group.name, len(group.members)
    result.complete = group.complete
    if not group.complete:
        result.notes.append(
            f"The orthogroup has more than {genome_orthologs.MAX_MEMBERS} genes; the "
            f"first {genome_orthologs.MAX_MEMBERS} are used."
        )
    builds = genome_reads.ready_builds(reader)
    wanted = _version_ids(params.genomes)
    searched = [b for b in builds if wanted is None or b[0].id in wanted]
    result.genomes_searched = [version.label for version, _ in searched]
    if wanted is not None:
        _note_unbuilt(wanted, searched, params.genomes, result.notes)
    found_anywhere = [
        p
        for p in genome_orthologs.place(reader, group.members, builds)
        if not (p.build["id"] == opened.build["id"] and p.gene["gene_id"] == gene_id)
    ]
    labels = set(result.genomes_searched)
    placed = [p for p in found_anywhere if p.version.label in labels]
    for p in found_anywhere:
        if p.version.label not in labels:
            result.in_other_genomes.setdefault(p.version.label, []).append(
                p.gene["gene_id"]
            )
    result.placed = _aligned(placed, query_protein, opened, result.notes)
    result.not_placed = _not_placed(reader, group.members, found_anywhere, found)
    return result


def _query_row(reader: Any, opened: _genome.Opened, name: str) -> dict[str, Any]:
    match = genome_reads.find_genes(reader, opened.build["id"], name)
    label = opened.version.label
    if not match.rows:
        raise fix_request(
            f"No gene '{name}' in {label}.",
            "Search genome_browser_genes with contains on gene_id or gene_name.",
        )
    if len(match.rows) > 1:
        ids = ", ".join(r["gene_id"] for r in match.rows)
        raise fix_request(
            f"'{name}' names several genes in {label}: {ids}.", "Ask with one gene id."
        )
    return match.rows[0]


def _query(label: str, row: dict[str, Any], protein: str | None) -> QueryGene:
    return QueryGene(
        genome=label,
        gene_id=row["gene_id"],
        gene_name=row.get("gene_name"),
        contig=row["contig"],
        start=row["gene_start"],
        end=row["gene_end"],
        strand=row["strand"],
        protein_length=len(protein.rstrip("*")) if protein else None,
    )


def _version_ids(genomes: list[str] | None) -> list[int] | None:
    if genomes is None:
        return None
    return [_genome.find_version(name).id for name in dict.fromkeys(genomes)]


def _note_unbuilt(
    wanted: list[int], searched: list, names: list[str], notes: list[str]
) -> None:
    """Name each asked-for genome left out for having no ready browser build."""
    have = {version.id for version, _ in searched}
    for name, version_id in zip(dict.fromkeys(names), wanted):
        if version_id not in have:
            notes.append(
                f"{name} has no genome browser build, so its genes weren't searched."
            )


def _aligned(
    placed: list[Placed], query: str | None, opened: _genome.Opened, notes: list[str]
) -> list[PlacedGene]:
    """Each placed gene; the first MAX_ALIGNED with protein identity to the query."""
    if query is None:
        notes.append("The query gene has no protein, so no identity is given.")
    elif len(query) > MAX_PROTEIN_LENGTH:
        notes.append(
            f"The query protein is over {MAX_PROTEIN_LENGTH:,} aa, so no identity is given."
        )
        query = None
    if query is not None and len(placed) > MAX_ALIGNED:
        notes.append(
            f"{MAX_ALIGNED} of {len(placed)} placed genes were aligned; the rest have no "
            "identity."
        )
    folders = _Folders(opened, notes)
    cells_left = MAX_ALIGN_CELLS
    out = []
    for index, p in enumerate(placed):
        gene = _placed(p)
        folder = folders.get(p) if query and index < MAX_ALIGNED else None
        protein = _longest_protein(folder, p.gene) if folder else None
        if protein:
            gene.protein_length = len(protein.rstrip("*"))
        if query and protein and len(protein) <= MAX_PROTEIN_LENGTH:
            cells = len(query) * len(protein)
            if cells > cells_left:
                cells_left = -1
            else:
                cells_left -= cells
                _set_identity(gene, genome_orthologs.protein_identity(query, protein))
        out.append(gene)
    if cells_left < 0:
        notes.append(
            "Some genes have no identity: this call's alignment work reached its limit. "
            "Narrow it with `genomes`."
        )
    return out


def _set_identity(gene: PlacedGene, found: genome_orthologs.Identity | None) -> None:
    if found is not None:
        gene.identity = found.identity
        gene.query_coverage = found.query_coverage
        gene.target_coverage = found.target_coverage


class _Folders:
    """Placed genes' cached genome folders; other genomes are waited for at most
    OTHER_GENOMES_WAIT_SECONDS in all, then noted as being prepared."""

    def __init__(self, opened: _genome.Opened, notes: list[str]) -> None:
        self.held: dict[int, Path | None] = {opened.build["id"]: opened.folder}
        self.deadline = time.monotonic() + OTHER_GENOMES_WAIT_SECONDS
        self.notes = notes

    def get(self, p: Placed) -> Path | None:
        build_id = p.build["id"]
        if build_id not in self.held:
            self.held[build_id] = self._fetch(p)
        return self.held[build_id]

    def _fetch(self, p: Placed) -> Path | None:
        wait = max(0.0, self.deadline - time.monotonic())
        try:
            return genome_cache.ready_dir(p.build, _ports.file_reader(), wait=wait)
        except genome_cache.GenomePreparing:
            self.notes.append(
                f"{p.version.label} is being prepared for reading; its genes are placed "
                "without identity. Ask again in a minute for it."
            )
        except genome_cache.GenomeFileProblem as exc:
            self.notes.append(
                f"{p.version.label}: {exc} Its genes are placed without identity."
            )
        return None


def _placed(p: Placed) -> PlacedGene:
    gene = p.gene
    return PlacedGene(
        genome=p.version.label,
        gene_id=gene["gene_id"],
        gene_name=gene.get("gene_name"),
        listed_as=p.member["gene_id"],
        contig=gene["contig"],
        start=gene["gene_start"],
        end=gene["gene_end"],
        strand=gene["strand"],
        browser_url=_genome.browser_link(p.version, gene["gene_id"]),
    )


def _longest_protein(folder: Path | None, row: dict[str, Any]) -> str | None:
    if folder is None or row["strand"] not in ("+", "-"):
        return None
    proteins = [c.protein for c in genome_files.codings(folder, row) if c.joined]
    return max(proteins, key=len) if proteins else None


def _not_placed(
    reader: Any,
    members: list[dict[str, Any]],
    placed: list[Placed],
    query_row: dict[str, Any],
) -> dict[str, list[str]]:
    seen = {p.member["gene_id"] for p in placed} | {query_row["gene_id"]}
    missing = [m for m in members if m["gene_id"] not in seen]
    species = genome_orthologs.species_names(reader, missing)
    out: dict[str, list[str]] = {}
    for member in missing:
        label = species.get(member.get("reference_id"), genome_orthologs.NO_SPECIES)
        out.setdefault(label, []).append(member["gene_id"])
    return out
