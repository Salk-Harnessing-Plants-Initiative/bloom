"""`bloomctl genome variants` — a genome version's population genotypes (VCF variant sets).

  upload    — load VCFs as a set: genotypes only, filtered sites, indexed pieces
  list      — every set, or one genome's, with its status and filters
  download  — a set's pieces and samples, checked against Bloom's record
"""

from __future__ import annotations

import click

from .download import download as download_cmd
from .list import list_sets as list_cmd
from .upload import upload as upload_cmd


@click.group(name="variants")
def variants() -> None:
    """A genome version's variant sets (population VCFs)."""


variants.add_command(upload_cmd)
variants.add_command(list_cmd)
variants.add_command(download_cmd)
