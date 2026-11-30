"""The recipe and plant ages a cleaned version recorded in its manifest entry."""

from __future__ import annotations

import logging
from typing import Optional

from bloom_mcp.manifest import AnalysisDir

from .ports import RecipeFrame

logger = logging.getLogger(__name__)

_OUTPUT_PREFIX = "bloommcp_output"
_OUTLIERS_PREFIX = "outliers_"
_CLEANED_SUFFIX = "_cleaned"
_PRE_RECIPE_NOTE = (
    "This cleaned version was made before recipe-based loads; for a "
    "pipeline-processed experiment it may hold one scan. Re-run qc_clean to "
    "include every scan."
)


def cleaned_recipe(
    stem: str, label: Optional[str]
) -> tuple[Optional[RecipeFrame], tuple[str, ...]]:
    """The recipe a cleaned version recorded, or the pre-recipe note when it has none."""
    if not label or not label.endswith(_CLEANED_SUFFIX) or label == "legacy_cleaned":
        return None, (_PRE_RECIPE_NOTE,)
    tool_class, version_id = "qc", label[: -len(_CLEANED_SUFFIX)]
    if version_id.startswith(_OUTLIERS_PREFIX):
        tool_class, version_id = "outliers", version_id[len(_OUTLIERS_PREFIX) :]
    try:
        entry = AnalysisDir(_OUTPUT_PREFIX, f"{stem}.csv", tool_class).get_version(
            version_id
        )
    except Exception:
        logger.warning(
            "cleaned version %s of %r: manifest entry unreadable; no recipe recorded",
            label,
            stem,
            exc_info=True,
        )
        return None, ()
    if entry is None or entry.recipe_key is None:
        return None, (_PRE_RECIPE_NOTE,)
    return (
        RecipeFrame(
            recipe_key=entry.recipe_key,
            recipe_kind=None,
            n_scans=entry.n_scans or 0,
            plant_age_days=entry.plant_age_days,
            plant_ages=tuple(entry.plant_ages or ()),
            excluded=tuple(sorted((entry.excluded_scans or {}).items())),
        ),
        (),
    )
