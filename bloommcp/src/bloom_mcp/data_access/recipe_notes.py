"""Caller-facing notes about the recipe and plant ages behind a frame."""

from __future__ import annotations

from typing import Optional

from .ports import ExperimentFrame, RecipeFrame

_REASON_WORDS = {
    "other_recipe": "other recipe",
    "legacy_only": "legacy only",
    "no_traits": "no traits",
    "other_age": "other age",
}
MIXED_AGE_WARNING = (
    "This data spans plant ages {ages} days. If accessions were scanned at "
    "different ages, age differences can read as genetic ones; run qc_clean "
    "with plant_age_days{then} to analyse one age."
)
# An outliers version is preferred over a plain clean, so it must be redone too.
_THEN_OUTLIERS = ", then remove_outliers,"


def load_note(recipe: Optional[RecipeFrame]) -> Optional[str]:
    """One line on what a raw read used and left out; None without a recipe."""
    if recipe is None:
        return None
    if recipe.recipe_key is not None:
        kind = f" ({recipe.recipe_kind})" if recipe.recipe_kind else ""
        parts = [f"Recipe {recipe.recipe_key}{kind}: {recipe.n_scans} scans."]
    else:
        parts = [f"Pinned source: {recipe.n_scans} scans."]
    if recipe.excluded:
        left = ", ".join(
            f"{n} {_REASON_WORDS.get(reason, reason)}" for reason, n in recipe.excluded
        )
        parts.append(f"Left out: {left}.")
    if recipe.other_recipes:
        others = ", ".join(f"{key} ({n} scans)" for key, n in recipe.other_recipes)
        parts.append(
            f"Other recipes: {others}. Pass recipe_key to use one "
            "(core_list_experiment_recipes lists them)."
        )
    if recipe.plant_age_days is not None:
        parts.append(f"Plant age: {recipe.plant_age_days} days.")
    elif len(recipe.plant_ages) > 1:
        parts.append(
            f"Plant ages: {_ages(recipe.plant_ages)} days, one scan per plant."
        )
    if recipe.scans_without_age:
        parts.append(f"{recipe.scans_without_age} scans have no plant age.")
    return " ".join(parts)


def analysis_notes(frame: ExperimentFrame, *, warn_mixed_ages: bool) -> list[str]:
    """The frame's own notes, plus the mixed-age warning when asked for and due."""
    notes = list(frame.notes)
    if (
        warn_mixed_ages
        and frame.recipe is not None
        and len(frame.recipe.plant_ages) > 1
    ):
        then = _THEN_OUTLIERS if frame.source.startswith("outliers_") else ""
        notes.append(
            MIXED_AGE_WARNING.format(ages=_ages(frame.recipe.plant_ages), then=then)
        )
    return notes


def _ages(ages: tuple[int, ...]) -> str:
    return ", ".join(str(a) for a in ages)
