"""`bloomctl genome` command group — reference genomes for the Cell Ranger workflow.

A genome has numbered versions; each is a gzipped FASTA and GTF in the genome-references
bucket, and a version's files never change once it is uploaded.

  upload    — store a FASTA and GTF as a genome's next version (a member: a new genome only)
  list      — every genome, its species and its versions, with their status
  download  — a version's FASTA and GTF, checked against Bloom's record
  index     — build a version's files for the genome browser (needs bloomctl[genome-index])
  annotation upload|download — a version's GO and pathway annotation builds
  variants upload|list|download — a version's population genotypes (needs bloomctl[genome-index])
"""

from __future__ import annotations

import click

from .annotation import annotation as annotation_cmd
from .download import download as download_cmd
from .index import index as index_cmd
from .list import list_genomes as list_cmd
from .upload import upload as upload_cmd
from .variants import variants as variants_cmd


@click.group(name="genome")
def genome() -> None:
    """Reference genome commands."""


genome.add_command(upload_cmd)
genome.add_command(list_cmd)
genome.add_command(download_cmd)
genome.add_command(index_cmd)
genome.add_command(annotation_cmd)
genome.add_command(variants_cmd)
