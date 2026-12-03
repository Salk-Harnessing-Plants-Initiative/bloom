"""The ortholog line every genome gene answer carries: the gene's orthogroup and its genes
by species, pointing to gene_orthologs for positions and protein identity."""

from __future__ import annotations

from pydantic import BaseModel

from bloom_mcp.data_access import genome_orthologs
from bloom_mcp.tools import _ports


class OrthologsOut(BaseModel):
    ortho_group: str | None
    genes: int = 0
    by_species: dict[str, int] = {}
    complete: bool = True
    note: str


def ortholog_lines(gene_ids: list[str]) -> dict[str, OrthologsOut]:
    """Each genome gene's ortholog line, from a few reads for all of them."""
    reader = _ports.table_reader()
    rows = genome_orthologs.genes_rows(reader, gene_ids)
    names = [r["ortho_group"] for r in rows.values() if r.get("ortho_group")]
    groups = genome_orthologs.orthogroups(reader, names) if names else {}
    species = genome_orthologs.species_names(
        reader, [m for g in groups.values() for m in g.members]
    )
    lines = {}
    for gene_id in dict.fromkeys(gene_ids):
        row = rows.get(gene_id) or {}
        group = groups.get(row.get("ortho_group") or "")
        if group is None:
            lines[gene_id] = OrthologsOut(
                ortho_group=None,
                note=f"No orthogroup is recorded in Bloom for {gene_id}.",
            )
            continue
        counts = genome_orthologs.by_species(group.members, species)
        size = f"{'at least ' if not group.complete else ''}{len(group.members)}"
        lines[gene_id] = OrthologsOut(
            ortho_group=group.name,
            genes=len(group.members),
            by_species=counts,
            complete=group.complete,
            note=f"{gene_id}'s orthogroup {group.name} has {size} genes in "
            f"{len(counts)} species; gene_orthologs places them in Bloom's genomes and "
            "compares their proteins.",
        )
    return lines
