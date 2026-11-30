"""Choose the recipe and scans a raw read loads, before any trait rows are read.

One recipe per frame (bloom#936): a pipeline writes one trait source per scan, so the
read groups scans by recipe instead of taking the newest source. With no pin, the
recipe covering the most scans is used (newest on a tie): the database's own default
is the most recently written recipe, which can cover a handful of scans.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

import pandas as pd

from bloom_mcp import supabase_client as _sc

from .ports import (
    ExperimentReadError,
    PlantAgeNotFoundError,
    RecipeFrame,
    RecipeNotFoundError,
)
from .trait_pivot import check_plant_ages, plant_ages

_RPC_LIST_TRAIT_RECIPES = "list_trait_recipes"
_RPC_TRAIT_RECIPE_COVERAGE = "get_trait_recipe_coverage"
_VIEW_SCANS = "cyl_scans_extended"
_INCLUDED = "included"
# Reasons a scan is left out, in the order notes list them.
EXCLUDED_REASONS = ("other_recipe", "legacy_only", "no_traits", "other_age")

Rpc = Callable[[str, dict], list[dict]]


@dataclass(frozen=True)
class RecipeSummary:
    """One recipe of an experiment, for choosing between them."""

    recipe_key: str
    recipe_kind: Optional[str]
    n_scans: int
    newest_source_id: Optional[int]
    ages: tuple[tuple[Optional[int], int], ...]
    is_default: bool


@dataclass(frozen=True)
class RecipeChoice:
    """The recipe a read uses and the scan IDs to fetch under it."""

    recipe: RecipeFrame
    scan_ids: list[int]


def experiment_scans(experiment_id: int) -> pd.DataFrame:
    """Every scan of the experiment: scan, plant, QR code and plant age."""
    try:
        response = (
            _sc.get_postgrest_client()
            .table(_VIEW_SCANS)
            .select("scan_id,plant_id,qr_code,plant_age_days")
            .eq("experiment_id", experiment_id)
            .execute()
        )
    except Exception as exc:
        raise ExperimentReadError(
            f"Could not list the scans of experiment {experiment_id}: the "
            "database read failed."
        ) from exc
    columns = ["scan_id", "plant_id", "plant_qr_code", "plant_age_days"]
    rows = [
        {
            "scan_id": r["scan_id"],
            "plant_id": r["plant_id"],
            "plant_qr_code": r.get("qr_code"),
            "plant_age_days": r.get("plant_age_days"),
        }
        for r in response.data
    ]
    return pd.DataFrame(rows, columns=columns)


def scans_at_age(
    scans: pd.DataFrame, plant_age_days: Optional[int], name: str
) -> pd.DataFrame:
    """The scans at ``plant_age_days``, or all scans when it is None."""
    if plant_age_days is None:
        return scans
    chosen = scans[scans["plant_age_days"] == plant_age_days]
    if chosen.empty:
        ages, _ = plant_ages(scans)
        listed = ", ".join(str(a) for a in ages) or "none recorded"
        raise PlantAgeNotFoundError(
            f"No scan of experiment {name!r} is at plant age {plant_age_days} "
            f"days. Ages present: {listed}."
        )
    return chosen


def choose_recipe(
    experiment_id: int,
    name: str,
    scans: pd.DataFrame,
    *,
    rpc: Rpc,
    recipe_key: Optional[str] = None,
    plant_age_days: Optional[int] = None,
) -> Optional[RecipeChoice]:
    """Resolve the recipe and included scans; None when the experiment has no traits."""
    chosen_scans = scans_at_age(scans, plant_age_days, name)
    scan_filter = (
        None if plant_age_days is None else [int(s) for s in chosen_scans["scan_id"]]
    )
    recipes = rpc(
        _RPC_LIST_TRAIT_RECIPES,
        {"experiment_ids_": [experiment_id], "scan_ids_": scan_filter},
    )
    if not recipes and recipe_key is None:
        return None
    if recipe_key is not None:
        recipe = next((r for r in recipes if r["recipe_key"] == recipe_key), None)
        if recipe is None:
            listed = ", ".join(r["recipe_key"] for r in recipes) or "none"
            raise RecipeNotFoundError(
                f"Recipe {recipe_key!r} not found for experiment {name!r}"
                f"{_age_suffix(plant_age_days)}. Recipes: {listed}."
            )
    else:
        recipe = default_recipe(recipes)

    coverage = rpc(
        _RPC_TRAIT_RECIPE_COVERAGE,
        {
            "experiment_ids_": [experiment_id],
            "scan_ids_": scan_filter,
            "recipe_key_": recipe["recipe_key"],
        },
    )
    included = {int(r["scan_id"]) for r in coverage if r["status"] == _INCLUDED}
    excluded = {reason: 0 for reason in EXCLUDED_REASONS}
    for r in coverage:
        if r["status"] != _INCLUDED:
            excluded[r["status"]] = excluded.get(r["status"], 0) + 1
    excluded["other_age"] = len(scans) - len(chosen_scans)

    included_scans = chosen_scans[chosen_scans["scan_id"].isin(included)]
    check_plant_ages(included_scans, name)
    ages, without_age = plant_ages(included_scans)
    others = sorted(
        (r for r in recipes if r["recipe_key"] != recipe["recipe_key"]),
        key=lambda r: -r["n_scans"],
    )
    frame_recipe = RecipeFrame(
        recipe_key=recipe["recipe_key"],
        recipe_kind=recipe.get("recipe_kind"),
        n_scans=len(included),
        plant_age_days=(
            plant_age_days
            if plant_age_days is not None
            else (ages[0] if len(ages) == 1 else None)
        ),
        plant_ages=ages,
        scans_without_age=without_age,
        excluded=tuple((k, v) for k, v in excluded.items() if v),
        other_recipes=tuple((r["recipe_key"], int(r["n_scans"])) for r in others),
    )
    return RecipeChoice(recipe=frame_recipe, scan_ids=sorted(included))


def default_recipe(recipes: list[dict]) -> dict:
    """The recipe covering the most scans, newest source on a tie."""
    return max(recipes, key=lambda r: (r["n_scans"], r.get("newest_source_id") or -1))


def summarise_recipes(experiment_id: int, *, rpc: Rpc) -> list[RecipeSummary]:
    """Each recipe with its scan count and the plant ages it covers."""
    recipes = rpc(
        _RPC_LIST_TRAIT_RECIPES, {"experiment_ids_": [experiment_id], "scan_ids_": None}
    )
    if not recipes:
        return []
    coverage = rpc(
        _RPC_TRAIT_RECIPE_COVERAGE,
        {"experiment_ids_": [experiment_id], "scan_ids_": None, "recipe_key_": None},
    )
    scans = experiment_scans(experiment_id)
    age_of = {
        int(sid): (None if pd.isna(age) else int(age))
        for sid, age in zip(scans["scan_id"], scans["plant_age_days"])
    }
    counts: dict[str, dict[Optional[int], int]] = {}
    for row in coverage:
        age = age_of.get(int(row["scan_id"]))
        for key in row.get("available_recipes") or []:
            per_age = counts.setdefault(key, {})
            per_age[age] = per_age.get(age, 0) + 1
    chosen = default_recipe(recipes)["recipe_key"]
    return [
        RecipeSummary(
            recipe_key=r["recipe_key"],
            recipe_kind=r.get("recipe_kind"),
            n_scans=int(r["n_scans"]),
            newest_source_id=r.get("newest_source_id"),
            ages=tuple(
                sorted(
                    counts.get(r["recipe_key"], {}).items(),
                    key=lambda kv: (kv[0] is None, kv[0] or 0),
                )
            ),
            is_default=r["recipe_key"] == chosen,
        )
        for r in sorted(recipes, key=lambda r: -r["n_scans"])
    ]


def _age_suffix(plant_age_days: Optional[int]) -> str:
    return "" if plant_age_days is None else f" at plant age {plant_age_days} days"
