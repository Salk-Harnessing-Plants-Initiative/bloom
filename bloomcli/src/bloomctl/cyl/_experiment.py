"""Turn an `--experiment-name` (and optional `--species`) into one experiment id.

Shared by `cyl download` and `cyl waves list` so both print the same matches and messages.
The search function is passed in, so each command keeps its own (patchable) search.
"""

from __future__ import annotations

from typing import Any, Callable

import click

from .._postgrest import queried
from ._resolve import Ambiguous, NoMatch, Resolved, classify


def resolve_experiment_id(
    client: Any,
    name: str,
    species: str | None,
    *,
    search: Callable[..., list[dict[str, Any]]],
) -> int:
    """The id of the one experiment matching ``name``; a ClickException for none or several."""
    # e.g. the RPC's >200-char guard, a permission error, a read timeout
    found = queried(
        "the experiment names", lambda: search(client, name, species=species)
    )
    outcome = classify(found)
    if isinstance(outcome, NoMatch):
        scope = f" for species {species!r}" if species else ""
        raise click.ClickException(f"No experiment matches {name!r}{scope}.")
    if isinstance(outcome, Ambiguous):
        listing = "\n".join(
            f"  {m.id}  {m.label}  {m.created or ''}" for m in outcome.candidates
        )
        raise click.ClickException(
            f"{len(outcome.candidates)} experiments match {name!r} — "
            f"narrow it (--species) or pass --experiment-id:\n{listing}"
        )
    assert isinstance(outcome, Resolved)
    click.echo(f"Matched: {outcome.match.label} (id {outcome.match.id})", err=True)
    return outcome.match.id
