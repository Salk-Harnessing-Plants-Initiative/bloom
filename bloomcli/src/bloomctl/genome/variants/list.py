"""`bloomctl genome variants list`: every variant set, or one genome's, with its status."""

from __future__ import annotations

import click

from ...credentials import DEFAULT_PROFILE
from ...scrna import _session
from ...scrna._text import visible
from .. import _files
from ..download import NAMED, Unavailable

COLUMNS = ("id, version_id, set_number, name, status, sample_count, variant_count, filters, "
           "citation, doi, withdrawn_reason")


@click.command(name="list")
@click.argument("genome", required=False)
@click.option("-p", "--profile", default=DEFAULT_PROFILE, show_default=True,
              help="Credentials profile to use.")
def list_sets(genome: str | None, profile: str) -> None:
    """List variant sets: all of them, or GENOME's (NAME, or NAME.vN for one version).

    One line per set: the version, set number, status, samples, variants and name, then its
    filters and source.
    """
    from ..._postgrest import queried

    named = None if genome is None else NAMED.fullmatch(genome)
    if genome is not None and (named is None or not _files.NAME_RULE.match(named["name"])):
        raise click.UsageError(f"GENOME must be a name ({_files.NAME_HELP}), optionally with .vN.")
    client = _session.connect(profile).client
    genomes = queried("genomes", lambda: client.table("genome_references").select("id, name")
                      .execute().data) or []
    names = {g["id"]: g["name"] for g in genomes}
    if named is not None and named["name"] not in names.values():
        raise Unavailable(f"No genome is named {named['name']!r}.")
    versions = queried("genome versions", lambda: client.table("genome_reference_versions")
                       .select("id, genome_id, version").execute().data) or []
    exact = {v["id"]: f"{names.get(v['genome_id'], '?')}.v{v['version']}" for v in versions}
    sets = queried("variant sets", lambda: client.table("genome_variant_sets").select(COLUMNS)
                   .execute().data) or []
    shown = 0
    for row in sorted(sets, key=lambda s: (exact.get(s["version_id"], ""), s["set_number"])):
        label = exact.get(row["version_id"], "?")
        if named is not None and not (label == genome or label.rsplit(".v", 1)[0] == genome):
            continue
        click.echo(_line(label, row))
        shown += 1
    if not shown:
        click.echo("No variant sets.", err=True)


def _line(label: str, row: dict) -> str:
    counts = (f"{row['sample_count']:,} samples, {row['variant_count']:,} variants"
              if row["sample_count"] is not None else "-")
    filters = row.get("filters") or {}
    kept = ("all sites" if not filters.get("pass_only") and filters.get("min_maf") is None
            else f"PASS, MAF >= {filters.get('min_maf')}, missing <= {filters.get('max_missing')}")
    source = "; ".join(x for x in (row.get("citation"), row.get("doi") and f"doi:{row['doi']}")
                       if x)
    parts = [label, f"s{row['set_number']}", row["status"], counts, visible(row["name"]), kept]
    if source:
        parts.append(visible(source))
    if row.get("withdrawn_reason"):
        parts.append(f"withdrawn: {visible(row['withdrawn_reason'])}")
    return "\t".join(parts)
