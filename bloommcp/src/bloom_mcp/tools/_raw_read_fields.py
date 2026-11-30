"""The ``recipe_key`` and ``plant_age_days`` inputs shared by tools that read raw traits.

Params-model tools use the ``*_field()`` defaults; plain-function tools use the
``Annotated`` types. Both carry the same checks, so a bad value fails at input, before
any read.
"""

from __future__ import annotations

from typing import Annotated, Any, Optional

from pydantic import Field

# The recipe_key forms the database allows (the cyl_trait_sources and cyl_datasets
# recipe_key CHECK constraints), plus the source-less `unattributed` recipe the
# recipe reads return. Change both together.
RECIPE_KEY_PATTERN = r"^([0-9a-f]{64}|legacy:[0-9]+|unattributed)$"

_RECIPE_KEY_DESCRIPTION = (
    "Use the scans computed with this trait recipe (see "
    "core_list_experiment_recipes). Omit to use the recipe covering the most "
    "scans (at plant_age_days, if given)."
)
_SOURCE_PINS_NOTE = " Mutually exclusive with source_id and run_id."
_PLANT_AGE_DESCRIPTION = (
    "Use only scans at this plant age. Needed when plants were scanned at more "
    "than one age."
)


def recipe_key_field(*, with_source_pins: bool = False) -> Any:
    """A ``recipe_key`` Params field; ``with_source_pins`` for tools that also take
    ``source_id``/``run_id``. Typed ``Any`` because it is a pydantic FieldInfo."""
    return Field(
        default=None,
        pattern=RECIPE_KEY_PATTERN,
        description=_RECIPE_KEY_DESCRIPTION
        + (_SOURCE_PINS_NOTE if with_source_pins else ""),
    )


def plant_age_days_field() -> Any:
    """A ``plant_age_days`` Params field (0 or more)."""
    return Field(default=None, ge=0, description=_PLANT_AGE_DESCRIPTION)


# For plain-function tools (default ``None`` in the signature).
RecipeKeyArg = Annotated[
    Optional[str],
    Field(
        pattern=RECIPE_KEY_PATTERN,
        description=_RECIPE_KEY_DESCRIPTION + _SOURCE_PINS_NOTE,
    ),
]
PlantAgeArg = Annotated[Optional[int], Field(ge=0, description=_PLANT_AGE_DESCRIPTION)]
