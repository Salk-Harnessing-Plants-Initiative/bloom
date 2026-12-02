"""`bloomctl cyl waves` — an experiment's waves (list), to pick one for `cyl download --wave-number`.

Scan counts use `cyl download`'s default plant-age range, so a wave's count equals the scans a
download of that wave fetches.
"""

from __future__ import annotations

from typing import Any

import click

from .._output import MACHINE_FORMATS, print_table, render, resolve_output_format
from .._postgrest import queried
from ..credentials import DEFAULT_PROFILE

WAVE_COLUMNS = ["Wave", "Name", "Scans"]
WAVE_FIELDS = ["wave_number", "wave_name", "scan_count"]

# cyl download's default plant-age range (its --plant-age-min / --plant-age-max defaults).
AGE_MIN = 0
AGE_MAX = 1000
AGE_NOTE = (
    f"Scan counts include only scans with a plant age from {AGE_MIN} to {AGE_MAX} days, the range "
    "cyl download fetches by default; scans with no recorded plant age are not counted or "
    "downloaded."
)


@click.group(name="waves")
def waves() -> None:
    """Cylinder wave commands."""


def experiment_exists(client: Any, experiment_id: int) -> bool:
    """True if a live (not deleted) cylinder experiment has this id."""
    rows = (
        client.table("cyl_experiments")
        .select("id")
        .eq("id", experiment_id)
        .is_("deleted_at", "null")
        .limit(1)
        .execute()
        .data
    )
    return bool(rows)


def fetch_waves(client: Any, experiment_id: int) -> list[dict[str, Any]]:
    """The experiment's cyl_waves rows (id, number, name)."""
    return (
        client.table("cyl_waves")
        .select("id, number, name")
        .eq("experiment_id", experiment_id)
        .execute()
        .data
        or []
    )


def count_wave_scans(client: Any, wave_id: int) -> int | None:
    """Scans in the wave within the default age range; None if the API returned no count."""
    return (
        client.table("cyl_scans_extended")
        .select("scan_id", count="exact")
        .eq("wave_id", wave_id)
        .gte("plant_age_days", AGE_MIN)
        .lte("plant_age_days", AGE_MAX)
        .limit(1)
        .execute()
        .count
    )


def wave_sort_key(wave: dict[str, Any]) -> tuple[bool, int, int]:
    """By number, waves with no number last, ties by id."""
    number = wave.get("number")
    return (number is None, number if number is not None else 0, wave.get("id") or 0)


def wave_label(wave: dict[str, Any]) -> str:
    number = wave.get("number")
    return (
        f"wave {number}" if number is not None else f"the wave with id {wave.get('id')}"
    )


def build_wave_record(wave: dict[str, Any], scan_count: int) -> dict[str, Any]:
    return {
        "wave_number": wave.get("number"),
        "wave_name": wave.get("name"),
        "scan_count": scan_count,
    }


def build_wave_row(record: dict[str, Any]) -> list[str]:
    return ["" if record[f] is None else str(record[f]) for f in WAVE_FIELDS]


@waves.command(name="list")
@click.option(
    "--experiment-id",
    "--experiment_id",
    "experiment_id",
    type=int,
    default=None,
    help="The experiment, by id.",
)
@click.option(
    "--experiment-name",
    "--experiment_name",
    "experiment_name",
    default=None,
    help="The experiment, by name (case-insensitive substring), as in `cyl download`.",
)
@click.option(
    "--species", default=None, help="Narrow --experiment-name to one species."
)
@click.option(
    "--output",
    "output_fmt",
    type=click.Choice(MACHINE_FORMATS),
    default=None,
    help="Emit machine-readable output (csv/json) instead of the table.",
)
@click.option("--json", "as_json", is_flag=True, help="Alias for --output json.")
@click.option(
    "-p",
    "--profile",
    default=DEFAULT_PROFILE,
    show_default=True,
    help="Credentials profile to use.",
)
def list_waves(
    experiment_id: int | None,
    experiment_name: str | None,
    species: str | None,
    output_fmt: str | None,
    as_json: bool,
    profile: str,
) -> None:
    """List a cylinder experiment's waves with their scan counts.

    Pick a wave for `bloomctl cyl download --wave-number`.
    """
    from ..cli import _authed_client
    from . import download as _download
    from ._experiment import resolve_experiment_id

    if (experiment_id is None) == (experiment_name is None):
        raise click.UsageError(
            "Pass exactly one of --experiment-id or --experiment-name."
        )
    if species and experiment_name is None:
        raise click.UsageError("--species only applies with --experiment-name.")
    output_fmt = resolve_output_format(
        output_fmt, as_json
    )  # --json aliases --output json

    client = _authed_client(profile)
    if experiment_name is not None:
        experiment_id = resolve_experiment_id(
            client, experiment_name, species, search=_download.search_experiments
        )
    elif not queried(
        "the experiment", lambda: experiment_exists(client, experiment_id)
    ):
        raise click.ClickException(f"Experiment {experiment_id} not found.")

    found = sorted(
        queried("the waves", lambda: fetch_waves(client, experiment_id)),
        key=wave_sort_key,
    )
    records = []
    for wave in found:
        count = queried(
            f"the scan count of {wave_label(wave)}",
            lambda w=wave: count_wave_scans(client, w["id"]),
        )
        if count is None:
            raise click.ClickException(
                f"Bloom returned no scan count for {wave_label(wave)}."
            )
        records.append(build_wave_record(wave, count))

    if output_fmt:
        click.echo(render(records, WAVE_FIELDS, output_fmt))
    else:
        print_table(
            f"Waves — experiment {experiment_id}",
            WAVE_COLUMNS,
            [build_wave_row(r) for r in records],
            empty="No waves found.",
        )
    if records:
        click.echo(AGE_NOTE, err=True)
