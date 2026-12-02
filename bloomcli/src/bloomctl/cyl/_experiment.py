"""Experiment selection shared by `cyl download` and `cyl waves list`.

- `resolve_experiment_id`: turn an `--experiment-name` (and optional `--species`) into one id,
  with the same matches and messages in both commands.
- `PLANT_AGE_MIN_DEFAULT` / `PLANT_AGE_MAX_DEFAULT`: `cyl download`'s default age window, which
  `cyl waves list` counts with, so a wave's count equals what a download of that wave fetches.
"""

from __future__ import annotations

from typing import Any, Callable

import click

from .._postgrest import queried
from ._resolve import Ambiguous, NoMatch, Resolved, classify

PLANT_AGE_MIN_DEFAULT = 0
PLANT_AGE_MAX_DEFAULT = 1000


def search_experiments(client: Any, query: str, species: str | None = None) -> list[dict[str, Any]]:
    """Server-side experiment name search via the cyl_experiment_search RPC (trigram-indexed).

    The query (and optional species) are passed as bound RPC arguments — never concatenated into
    SQL — so no user text can alter the query. Returns matching live experiments (id, name,
    species_name, created_at), capped server-side.
    """
    params: dict[str, Any] = {"p_query": query}
    if species:
        params["p_species"] = species
    return client.rpc("cyl_experiment_search", params).execute().data or []


def resolve_experiment_id(
    client: Any,
    name: str,
    species: str | None,
    *,
    search: Callable[..., list[dict[str, Any]]] | None = None,
) -> int:
    """The id of the one experiment matching ``name``; a ClickException for none or several."""
    search = search or search_experiments
    # e.g. the RPC's >200-char guard, a permission error, a read timeout
    found = queried("the experiment names", lambda: search(client, name, species=species))
    outcome = classify(found)
    if isinstance(outcome, NoMatch):
        scope = f" for species {species!r}" if species else ""
        raise click.ClickException(f"No experiment matches {name!r}{scope}.")
    if isinstance(outcome, Ambiguous):
        listing = "\n".join(f"  {m.id}  {m.label}  {m.created or ''}" for m in outcome.candidates)
        raise click.ClickException(
            f"{len(outcome.candidates)} experiments match {name!r} — "
            f"narrow it (--species) or pass --experiment-id:\n{listing}"
        )
    assert isinstance(outcome, Resolved)
    click.echo(f"Matched: {outcome.match.label} (id {outcome.match.id})", err=True)
    return outcome.match.id
