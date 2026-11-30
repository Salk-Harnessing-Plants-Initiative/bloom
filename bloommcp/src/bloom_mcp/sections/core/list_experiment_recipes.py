"""core_list_experiment_recipes — discovery tool: the trait recipes behind an experiment.

A recipe is the pipeline, model and code that computed a scan's traits. Raw reads load
one recipe at a time (bloom#936); this lists them so a caller can pin one.
"""

from bloom_mcp.data_access import ExperimentReadError, RecipeSelectable
from bloom_mcp.tools import _ports


def list_experiment_recipes(experiment: str) -> str:
    """List an experiment's trait recipes, their scan counts and plant ages.

    Use this before qc_clean/qc_inspect/load_experiment_data or the trait plots to
    choose a recipe_key or plant_age_days. Not applicable on a non-Supabase backend.

    Args:
        experiment: experiment identifier from list_available_experiments
    """
    reader = _ports.reader()
    if not isinstance(reader, RecipeSelectable):
        return (
            "Recipe selection is not applicable for the active backend — this "
            "deployment has no recipe-tracked raw data."
        )
    try:
        recipes = reader.list_recipes(experiment)
    except ExperimentReadError as exc:
        return str(exc)
    if not recipes:
        return f"{experiment!r} has no trait data on record."

    lines = [f"{len(recipes)} recipe(s) for {experiment!r}:"]
    for r in recipes:
        kind = f" ({r.recipe_kind})" if r.recipe_kind else ""
        default = (
            "  <- used when neither recipe_key nor plant_age_days is given"
            if r.is_default
            else ""
        )
        lines.append(f"  recipe_key={r.recipe_key}{kind}: {r.n_scans} scans{default}")
        if r.ages:
            ages = ", ".join(
                f"{'no age' if age is None else f'{age} days'}: {n}"
                for age, n in r.ages
            )
            lines.append(f"    plant ages: {ages}")
    return "\n".join(lines)
