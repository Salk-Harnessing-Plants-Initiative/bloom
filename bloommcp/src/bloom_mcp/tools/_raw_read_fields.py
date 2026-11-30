"""The ``recipe_key`` and ``plant_age_days`` fields shared by tools that read raw traits."""

from __future__ import annotations

from typing import Any

from pydantic import Field

# The forms the database allows for cyl_trait_sources.recipe_key, plus the
# source-less `unattributed` recipe: a bad key fails at input, before any read.
RECIPE_KEY_PATTERN = r"^([0-9a-f]{64}|legacy:[0-9]+|unattributed)$"


def recipe_key_field(*, with_source_pins: bool = False) -> Any:
    exclusive = (
        " Mutually exclusive with source_id and run_id." if with_source_pins else ""
    )
    return Field(
        default=None,
        pattern=RECIPE_KEY_PATTERN,
        description="Use the scans computed with this trait recipe (see "
        "core_list_experiment_recipes). Omit to use the recipe covering the "
        f"most scans.{exclusive}",
    )


def plant_age_days_field() -> Any:
    return Field(
        default=None,
        ge=0,
        description="Use only scans at this plant age. Needed when plants were "
        "scanned at more than one age.",
    )
