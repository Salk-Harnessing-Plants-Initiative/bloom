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
    "pipeline-processed experiment it may hold one scan. Re-run {rerun} to "
    "include every scan."
)
# An outliers version is preferred over a plain clean, so both must be redone.
_RERUN_QC = "qc_clean"
_RERUN_OUTLIERS = "qc_clean, then remove_outliers,"


def cleaned_recipe(
    stem: str, label: Optional[str]
) -> tuple[Optional[RecipeFrame], tuple[str, ...]]:
    """The recipe a cleaned version recorded, or the pre-recipe note when it has none."""
    if not label or not label.endswith(_CLEANED_SUFFIX) or label == "legacy_cleaned":
        return None, (_PRE_RECIPE_NOTE.format(rerun=_RERUN_QC),)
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
    # Every read since recipe loads records n_scans; a source pin records no recipe_key.
    if entry is None or entry.n_scans is None:
        rerun = _RERUN_OUTLIERS if tool_class == "outliers" else _RERUN_QC
        return None, (_PRE_RECIPE_NOTE.format(rerun=rerun),)
    return (
        RecipeFrame(
            recipe_key=entry.recipe_key,
            recipe_kind=None,
            n_scans=entry.n_scans,
            plant_age_days=entry.plant_age_days,
            plant_ages=tuple(entry.plant_ages or ()),
            excluded=tuple(sorted((entry.excluded_scans or {}).items())),
        ),
        (),
    )
