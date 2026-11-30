"""plot_trait_boxplots — boxplots of trait values grouped by genotype (#466).

Converged onto the ``@as_mcp_tool`` contract every other tool in this folder uses (Pydantic
I/O, structured ``BloomMCPError``, one stamped ``Provenance``, versioned ``ResultStore``
persistence) — the same read-only, pre-clean EDA pattern as ``qc_inspect``: reads the raw
frame via the :class:`ExperimentReader` port (no ``require_clean``).

Delegates rendering to ``sleap_roots_analyze.visualization.create_trait_boxplots_by_genotype``
(or its ``_batched`` counterpart above ``_viz_shared.TRAIT_BATCH_THRESHOLD`` traits); this file
owns no plotting logic of its own. A batched render persists one committed output per page —
mirroring ``pca_analysis``'s ``include_plots`` multi-figure handling — rather than a single
figure.

Requires an auto-detected genotype column on the read frame (no override parameter — this is a
wrapper-layer convergence, not new capability); a frame with none detected raises a structured
error rather than returning a message string, same as today's behavior otherwise.

Persists a versioned run under its own tool class ``trait_boxplots`` (not the shared, unclaimed
legacy ``viz`` slot — see ``openspec/changes/converge-bloommcp-viz-tools/design.md`` for why).

**Two disclosure gaps closed in #466's review** (mirrors ``plot_trait_histograms``):
``resolved_trait_columns`` records the exact trait columns used — including when
``trait_columns`` was omitted and auto-detection resolved them — both in the result and stamped
into the persisted run's ``params``, so a later reader of the manifest doesn't have to
re-run (data-dependent) auto-detection against data that may have drifted; and ``page_traits``
names which traits landed on which page of a batched (paginated) render, previously only
discoverable by opening an image and reading its axis labels.

**Unlike ``plot_correlation_matrix``, a zero-variance or all-NaN trait is NOT guarded or
disclosed here** — a constant trait renders as a degenerate boxplot with no error and no flag
in the result, an all-NaN trait's delegate-rendered panel shows a literal ``"No data"`` text
(confirmed against the live delegate, not assumed) rather than being silently blank, and
neither is the far more consequential gap that a genotype group reduced to
a handful of points by missingness renders as a normal-looking box with zero signal (no sample
size disclosed anywhere, not even in the subplot title — unlike ``plot_trait_histograms``,
whose delegate titles each panel ``f"{trait}\n(n={count})"``). This is a real, unmitigated
scientific-rigor gap, not mere polish: a box built from 2 points looks identical to one built
from 200. Tracked at
https://github.com/Salk-Harnessing-Plants-Initiative/bloom/issues/748 (#466 review; re-scoped
in round 5 to lead with this exact gap, priority raised further in round 6).
"""

from __future__ import annotations

from shutil import rmtree
from typing import Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pydantic import BaseModel, ConfigDict, Field
from sleap_roots_analyze.visualization import (
    create_trait_boxplots_by_genotype,
    create_trait_boxplots_by_genotype_batched,
)

from bloom_mcp.contract import BloomMCPError, Provenance, RunLinks, as_mcp_tool
from bloom_mcp.data_access import ExperimentReadError
from bloom_mcp.result_store import CommitFailedError, ManifestReadError
from bloom_mcp.data_access.recipe_notes import load_note
from bloom_mcp.tools import _ports
from bloom_mcp.tools._plots import FIGURE_REGISTRY_LOCK, call_with_figure_cleanup
from bloom_mcp.tools._qc_shared import _validate_experiment_name

from ._viz_shared import TRAIT_BATCH_THRESHOLD, resolve_trait_columns

_TOOL_CLASS = "trait_boxplots"
_PNG_STEM = "trait_boxplots"
# create_trait_boxplots_by_genotype_batched's own internal page size — independent of
# TRAIT_BATCH_THRESHOLD (which only decides WHETHER to batch). Not overridden by this
# tool's call, so it is safe to use for computing which trait landed on which page;
# test_plot_trait_boxplots_tool.py pins this against the live delegate signature so a
# future sleap-roots-analyze bump that changes it is caught, not silently desynced.
_DELEGATE_BATCH_SIZE = 16


class PlotTraitBoxplotsParams(BaseModel):
    """Inputs for ``plot_trait_boxplots``. No ``seed`` — rendering is deterministic."""

    # extra="forbid": an unknown field isn't currently exploitable (it would be dropped
    # before persistence either way), but silently accepting it masks a caller typo
    # (#466 review round 5, matching the recommendation already made on sibling PR #726).
    model_config = ConfigDict(extra="forbid")

    experiment: str = Field(
        ..., description="Experiment identifier from list_available_experiments."
    )
    trait_columns: Optional[list[str]] = Field(
        default=None,
        description="Subset of trait columns to plot; omit to use all detected traits. "
        "An explicit empty list is rejected rather than treated as 'all traits'.",
    )
    user_label: Optional[str] = Field(
        default=None,
        description="Optional slug appended to the version directory name.",
    )
    recipe_key: Optional[str] = Field(
        default=None,
        description="Use the scans computed with this trait recipe (see "
        "core_list_experiment_recipes). Omit to use the recipe covering the "
        "most scans.",
    )
    plant_age_days: Optional[int] = Field(
        default=None,
        description="Use only scans at this plant age. Needed when plants were "
        "scanned at more than one age.",
    )


class PlotTraitBoxplotsResult(RunLinks):
    """A small summary + links to the persisted boxplot run."""

    experiment: str
    source: str
    genotype_column: str
    n_traits_plotted: int
    batched: bool = Field(
        description="True once the selection exceeds TRAIT_BATCH_THRESHOLD traits, in which "
        "case the render is paginated (see n_pages)."
    )
    n_pages: int = Field(
        description="Number of committed output pages (1 when not batched)."
    )
    resolved_trait_columns: list[str] = Field(
        description="The exact trait columns used to render/persist this run, in selection "
        "order — recorded even when trait_columns was omitted (auto-detected).",
    )
    page_traits: dict[str, list[str]] = Field(
        description="Maps each committed output filename to the trait columns rendered on "
        "that page (a single entry, covering every resolved_trait_columns, when not batched) "
        "— otherwise only discoverable by opening the image and reading its axis labels.",
    )


@as_mcp_tool(
    input_model=PlotTraitBoxplotsParams,
    output_model=PlotTraitBoxplotsResult,
    errors=(ExperimentReadError, CommitFailedError, ManifestReadError),
)
def plot_trait_boxplots(
    params: PlotTraitBoxplotsParams, *, provenance: Provenance
) -> PlotTraitBoxplotsResult:
    """Render boxplots-by-genotype for ``experiment``'s **raw, uncleaned** traits and persist
    them. No QC cleaning has been applied — this is a pre-clean EDA view, the same category as
    ``qc_inspect``."""
    reader = _ports.reader()
    store = _ports.store()

    _validate_experiment_name(params.experiment)

    frame = reader.load_experiment(
        params.experiment,
        version="raw",
        recipe_key=params.recipe_key,
        plant_age_days=params.plant_age_days,
    )

    if frame.genotype_col is None:
        raise BloomMCPError(
            code="assumption_violated",
            message=f"No genotype column detected in {params.experiment!r}. Cannot group by "
            f"genotype.",
            remedy="Ensure the experiment has a detectable genotype column, or use a "
            "different experiment.",
        )

    trait_cols = resolve_trait_columns(frame, params.trait_columns, params.experiment)
    batched = len(trait_cols) > TRAIT_BATCH_THRESHOLD

    prov = provenance.model_copy(
        update={
            "based_on_version": frame.source,
            "params": {**provenance.params, "resolved_trait_columns": trait_cols},
        }
    )
    run = store.create_run(
        experiment=params.experiment,
        tool_class=_TOOL_CLASS,
        provenance=prov,
        user_label=params.user_label,
        source_csv=_ports.raw_source_for(params.experiment),
        source=frame.resolved_source,
        recipe=frame.recipe,
    )
    figures: list = []
    try:
        # call_with_figure_cleanup (#721, landed via PR #726) holds FIGURE_REGISTRY_LOCK for
        # the delegate call — allocating figures mutates the shared global matplotlib
        # registry, which a concurrent figure-creating call elsewhere in the process could
        # otherwise interleave with (see the lock's own comment in bloom_mcp.tools._plots)
        # — and, if the delegate raises after allocating, closes what it allocated before
        # re-raising, still under the lock. That second half is what closes #725 for
        # this tool: a *_batched delegate failing on page N has already registered pages
        # 1..N-1, which `figures` (still []) could never reach in `finally` below. The
        # list() stays inside the callable so the batched generator is consumed under the
        # lock, not lazily afterwards.
        def _render() -> list:
            if batched:
                return list(
                    create_trait_boxplots_by_genotype_batched(
                        frame.df, trait_cols, genotype_col=frame.genotype_col
                    )
                )
            return [
                create_trait_boxplots_by_genotype(
                    frame.df, trait_cols, genotype_col=frame.genotype_col
                )
            ]

        figures = call_with_figure_cleanup(_render)

        outputs: dict[str, str] = {}
        page_traits: dict[str, list[str]] = {}
        for i, fig in enumerate(figures, start=1):
            name = f"{_PNG_STEM}.png" if not batched else f"{_PNG_STEM}_page{i}.png"
            fig.savefig(run.staging_dir / name, dpi=150, bbox_inches="tight")
            outputs[name] = name
            start = (i - 1) * _DELEGATE_BATCH_SIZE
            page_traits[name] = (
                trait_cols[start : start + _DELEGATE_BATCH_SIZE]
                if batched
                else list(trait_cols)
            )
        stored = store.commit(run, outputs)
    except Exception:
        rmtree(run.staging_dir, ignore_errors=True)
        raise
    finally:
        # Held for the SAME reason as the creation call above, and this is not
        # belt-and-braces: plt.close -> Gcf.destroy_fig scans `Gcf.figs.values()` to
        # find the manager owning each figure, and that scan is unsynchronized. A
        # concurrent locked create (Gcf.set_active -> `figs[num] = manager` +
        # move_to_end) mutating the dict mid-scan raises RuntimeError("OrderedDict
        # mutated during iteration"). Creation-only locking therefore does NOT close
        # the race it claims to (#466 review round 7). Skipped entirely when creation
        # failed before allocating anything, so the error path adds no lock traffic.
        if figures:
            with FIGURE_REGISTRY_LOCK:
                for fig in figures:
                    plt.close(fig)

    return PlotTraitBoxplotsResult(
        experiment=params.experiment,
        source=frame.source,
        data_notes=[n for n in [load_note(frame.recipe)] if n],
        genotype_column=frame.genotype_col,
        n_traits_plotted=len(trait_cols),
        batched=batched,
        n_pages=len(figures),
        resolved_trait_columns=trait_cols,
        page_traits=page_traits,
        run_ref=stored.run_ref,
        version_dir=stored.version_dir,
        manifest_path=stored.manifest_path,
        outputs=dict(stored.output_keys),
        output_links=stored.output_links,
    )
