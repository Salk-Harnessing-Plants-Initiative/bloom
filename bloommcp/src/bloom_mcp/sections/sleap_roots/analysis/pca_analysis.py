"""pca_analysis — PCA on a cleaned experiment, delegating to sleap-roots-analyze.

The first granular **consumer** (Tier 4 / #308): it reads a *cleaned* experiment
through the :class:`ExperimentReader` port with ``require_clean=True`` and delegates
**all** PCA to ``sleap_roots_analyze.perform_pca_analysis``, wrapping the result into
the upstream typed :class:`PCAResult` via ``PCAResult.from_pca_dict``. The MCP owns no
PCA math — no standardization, eigendecomposition, component selection, or loadings
computation of its own, and it never touches the vendored ``bloom_mcp.pca``.

**Consume, don't re-clean.** ``perform_pca_analysis`` silently ``dropna()``s, so running
it on raw data is uncontrolled sample loss. Requiring a cleaned version is necessary but
not sufficient: the reader's cleaned frame guarantees no-NaN only in its *surviving* trait
columns (``frame.trait_cols``). So the tool restricts the selection to that certified set —
a requested column outside it (or one that still carries a non-finite value) is rejected
with ``invalid_input`` / ``assumption_violated`` rather than silently row-dropped — making
the delegate's internal ``dropna()`` a genuine no-op over the sample set ``qc_clean``
certified.

**Deterministic in this tool's regime.** PCA here fits via sklearn's ``svd_solver="auto"``,
which selects the deterministic ``covariance_eigh`` path for the tabular-phenotyping regime
this tool serves (few trait columns, many samples). There ``random_state`` is inert, so the
tool declares no ``random_state`` and records ``seed = None`` (matching ``qc_clean``). The
delegate still hard-codes an internal seed, so a fit that fell into sklearn's randomized
path (a very wide selection — see the design doc's Risks) would remain *reproducible*, but
``seed = None`` would then under-describe it; that boundary is documented rather than
silently assumed. It persists a versioned run under tool class ``pca`` — the loadings +
component scores as CSVs and the serialized ``PCAResult`` — recording ``based_on_version`` =
the consumed cleaned version and content-addressing the consumed frame via ``source_csv`` so
the ``qc_clean`` → ``pca_analysis`` lineage is recoverable, and returns a variance summary +
links (never the score/loadings matrices inline).

**Optional plots (#426).** ``include_plots=True`` generates figures via the four
catalog plotters in ``_pca_plot_calls`` (``plots`` narrows the selection; omit for
all four) and persists them as additional ``*.png`` entries in the existing
``outputs`` field — no new result field, no matplotlib import on the default
``include_plots=False`` path. Figure construction is delegated entirely to
``bloom_mcp.tools._plots`` (validate/generate/close), which is tool-agnostic and
meant to be reused verbatim by the upcoming UMAP tool (#425).

**Optional font-style override (#661).** ``plot_font_family``/``plot_font_size`` are
forwarded into ``_plots.generate_figures``, which applies them uniformly to every
generated figure's title, axis labels, tick labels, standalone annotation text (e.g.
``create_pca_biplot``'s arrow labels, ``create_pca_scree_plot``'s bar annotations,
``create_feature_contribution_heatmap``'s seaborn cell values), figure-level text (e.g. a
``fig.suptitle``), and legend text/title before it is persisted. Both default to ``None``
(no override, identical to pre-#661 styling) and are ignored when ``include_plots=False``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from sleap_roots_analyze import PCAResult, perform_pca_analysis

from bloom_mcp.contract import BloomMCPError, Provenance, RunLinks, as_mcp_tool
from bloom_mcp.data_access import (
    CleanedVersionRequiredError,
    ExperimentFrame,
    ExperimentReadError,
)
from bloom_mcp.result_store import CommitFailedError, ManifestReadError
from bloom_mcp.data_access.recipe_notes import analysis_notes
from bloom_mcp.tools import _ports
from bloom_mcp.tools._consumer_utils import _build_output_frame, snapshot_frame
from bloom_mcp.tools._plots import (
    MAX_PLOT_FONT_SIZE,
    check_plot_style_ceiling,
    close_figures,
    generate_figures,
    validate_plot_keys,
)
from bloom_mcp.tools._qc_shared import _validate_trait_subset

_TOOL_CLASS = "pca"
_LOADINGS_NAME = "loadings.csv"
_SCORES_NAME = "scores.csv"
_RESULT_NAME = "pca_result.json"

# Valid plot keys — four upstream plotters callable from PCA outputs.
# create_variance_decomposition_plot excluded: requires a heritability pipeline
# frame not derivable from PCA outputs (see design.md).
_PCA_CATALOG_KEYS: frozenset[str] = frozenset(
    {
        "create_pca_scree_plot",
        "create_pca_biplot",
        "create_feature_contribution_plot",
        "create_feature_contribution_heatmap",
    }
)

# plot_font_size's ceiling (#721) lives in bloom_mcp.tools._plots as MAX_PLOT_FONT_SIZE —
# shared with umap_analysis.py so the two tools can't silently desync on the same value.


class PCAAnalysisParams(BaseModel):
    """Inputs for ``pca_analysis``. No ``seed`` — PCA here is deterministic."""

    experiment: str = Field(
        ...,
        description="Experiment identifier (from list_available_experiments) "
        "to analyze. Must have a cleaned version "
        "produced by qc_clean; pca_analysis consumes it (require_clean). Resolves the most "
        "recent outlier trim when one exists for the experiment, not merely the most "
        "recent clean.",
    )
    version: str | None = Field(
        default=None,
        description="Pin the analysis to a specific committed cleaned version "
        "(e.g. 'v2'; see list_existing_analyses). Omit to use the latest "
        "cleaned version, same as today.",
    )
    trait_columns: list[str] | None = Field(
        default=None,
        description="Subset of cleaned trait columns to analyze; omit to use all "
        "certified-clean traits. Each must be a cleaned trait column of the experiment. "
        "Pass at least one column with no duplicates (an empty list is rejected).",
    )
    standardize: bool = Field(
        default=True,
        description="Z-score each trait before PCA (matches the recorded golden).",
    )
    explained_variance_threshold: float = Field(
        default=0.95,
        ge=0.0,
        le=1.0,
        description="Cumulative-variance threshold for automatic component selection; "
        "used only when n_components is omitted.",
    )
    n_components: int | None = Field(
        default=None,
        ge=1,
        description="Fixed number of components; overrides the variance threshold. "
        "Clamped to the number of selected features (never raises if larger).",
    )
    include_plots: bool = Field(
        default=False,
        description="If true, generate and persist PCA plots as run artifacts. "
        "Returned as additional entries in outputs (object-key links). "
        "When false (default), behavior is identical to pre-plots behavior.",
    )
    plots: list[str] | None = Field(
        default=None,
        description="Subset of plot keys to generate; omit (None) to generate all four "
        "available plots when include_plots=True. Ignored when include_plots=False. "
        "Valid keys: create_pca_scree_plot, create_pca_biplot, "
        "create_feature_contribution_plot, create_feature_contribution_heatmap.",
    )
    plot_font_family: str | None = Field(
        default=None,
        description="Font family override (e.g. 'serif', 'DejaVu Sans') applied to every "
        "text element (title, axis labels, tick labels, annotations, legend text/title) "
        "on each generated plot. Omit for each plot's default matplotlib styling. Ignored "
        "when include_plots=False. An unrecognized family name is not rejected — it "
        "silently falls back to matplotlib's default font rather than erroring, so a "
        "typo won't surface as invalid_input.",
    )
    plot_font_size: float | None = Field(
        default=None,
        json_schema_extra={"exclusiveMinimum": 0, "maximum": MAX_PLOT_FONT_SIZE},
        description=f"Font size (points) override applied to every text element on each "
        f"generated plot (0-{MAX_PLOT_FONT_SIZE}, exclusive of 0). The upper bound is a "
        f"sanity ceiling on this LLM-driven input surface, not a design limit (#721). "
        f"Checked in the tool body — not a Pydantic Field constraint, so the rejection "
        f"message names the value you submitted and the ceiling, not just a field name. "
        f"A valid value has no effect when include_plots=False (nothing is rendered to "
        f"style); an out-of-range value is rejected as invalid_input regardless of "
        f"include_plots.",
    )
    plot_alpha: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Scatter-point transparency (0=fully transparent, 1=fully opaque) for "
        "create_pca_biplot. Has no effect on create_pca_scree_plot, "
        "create_feature_contribution_plot, or create_feature_contribution_heatmap — none of "
        "their upstream signatures accept alpha. Ignored (not rejected) when "
        "include_plots=False.",
    )
    user_label: str | None = Field(
        default=None,
        description="Optional slug appended to the version directory name.",
    )


class PCAAnalysisResult(RunLinks):
    """A small variance summary + links to the persisted PCA run (no matrices inline)."""

    experiment: str
    source: str
    n_samples: int
    n_features: int
    n_components: int
    feature_names: list[str]
    explained_variance_ratio: list[float]
    cumulative_variance_ratio: list[float]
    eigenvalues: list[float]
    dropped_constant_traits: list[str] = Field(
        default_factory=list,
        description=(
            "Certified trait columns the delegate silently dropped before fitting because "
            "they were constant (zero-variance) in this selection. Empty when none were "
            "dropped. n_features/feature_names already reflect the post-drop set."
        ),
    )


def _biplot_df(frame: ExperimentFrame) -> pd.DataFrame:
    """``create_pca_biplot``'s categorical-coloring check only recognizes ``object``
    dtype or ``CategoricalDtype`` — it does not recognize pandas's newer default
    ``StringDtype`` for string columns, so an uncast genotype column falls through to
    the numeric-coloring branch and raises ``ValueError``. Cast a copy so genotype
    coloring works instead of crashing (see design.md § "color_by decision").
    """
    if frame.genotype_col is None:
        return frame.df
    df = frame.df.copy()
    df[frame.genotype_col] = df[frame.genotype_col].astype("category")
    return df


def _pca_plot_calls(
    result_dict: dict,
    pca: PCAResult,
    frame: ExperimentFrame,
    threshold: float,
    *,
    plot_alpha: float | None = None,
) -> dict:
    """Return zero-arg callables for each catalog plot key, lazily importing plotters.

    Plotters are imported here (not at module level) so that importing this
    module never pulls in matplotlib — the Tier-0 import-clean guarantee is
    maintained on the default no-plots path.

    ``plot_alpha`` is forwarded to ``create_pca_biplot`` only — the sole catalog plotter
    here whose upstream signature accepts it (see design.md's per-plotter support table) —
    and only when set, so an unset (``None``) value reproduces the plotter's own hardcoded
    default (``alpha=0.6``) exactly.
    """
    from sleap_roots_analyze import (
        create_feature_contribution_heatmap,
        create_feature_contribution_plot,
        create_pca_biplot,
        create_pca_scree_plot,
    )

    biplot_kwargs: dict = {}
    if plot_alpha is not None:
        biplot_kwargs["alpha"] = plot_alpha

    return {
        "create_pca_scree_plot": lambda: create_pca_scree_plot(
            result_dict, variance_threshold=threshold
        ),
        "create_pca_biplot": lambda: create_pca_biplot(
            result_dict,
            df=_biplot_df(frame),
            trait_names=list(pca.feature_names),
            color_by=frame.genotype_col,
            **biplot_kwargs,
        ),
        "create_feature_contribution_plot": lambda: create_feature_contribution_plot(
            result_dict,
            trait_names=list(pca.feature_names),
            n_components=pca.n_components,
            variance_threshold=threshold,
        ),
        # plot_type='loadings' forces a single Figure return (default 'both' → 2-tuple).
        "create_feature_contribution_heatmap": lambda: (
            create_feature_contribution_heatmap(
                result_dict,
                n_components=pca.n_components,
                n_features=len(pca.feature_names),
                plot_type="loadings",
            )
        ),
    }


def _loadings_frame(pca: PCAResult) -> pd.DataFrame:
    """Component loadings as features (rows) × components (columns)."""
    cols = [f"PC{i + 1}" for i in range(pca.n_components)]
    return pd.DataFrame(pca.loadings, index=pca.feature_names, columns=cols)


@as_mcp_tool(
    input_model=PCAAnalysisParams,
    output_model=PCAAnalysisResult,
    errors=(ExperimentReadError, CommitFailedError, ManifestReadError),
)
def pca_analysis(
    params: PCAAnalysisParams, *, provenance: Provenance
) -> PCAAnalysisResult:
    """Run PCA on a cleaned ``experiment`` via ``perform_pca_analysis`` and persist it."""
    reader = _ports.reader()
    store = _ports.store()

    # plot_font_size ceiling (#721): checked here, first, before any I/O — this field is
    # derived entirely from the request, not from the loaded experiment, so there's no
    # reason to pay for reader.load_experiment (a full data read) before rejecting a bad
    # one. Not a Pydantic Field(gt=0, le=...) constraint: a Field constraint's violation
    # is mapped by the contract layer's BloomMCPError.from_input_validation into a generic
    # message naming only the field and error type, never the submitted value or the
    # ceiling — see check_plot_style_ceiling's own docstring.
    check_plot_style_ceiling(
        params.plot_font_size, field_name="plot_font_size", max_value=MAX_PLOT_FONT_SIZE
    )

    # Consumer: require a cleaned version. A missing one is a precondition failure with a
    # concrete remedy — caught here so it carries "run qc_clean first" rather than the
    # contract's generic tool_error message for the declared read error.
    # #626: an explicit version selector is opt-in; omitting it makes this call
    # identical to before this change (no version kwarg -> Protocol default "latest").
    version_kwargs = {} if params.version is None else {"version": params.version}
    try:
        frame = reader.load_experiment(
            params.experiment, require_clean=True, **version_kwargs
        )
    except CleanedVersionRequiredError:
        raise BloomMCPError(
            code="tool_error",
            message=(
                f"No cleaned version of {params.experiment!r} exists; pca_analysis "
                f"requires a cleaned input."
            ),
            remedy=f"Run qc_clean on {params.experiment!r} first, then retry pca_analysis.",
        ) from None

    if params.trait_columns is None:
        trait_cols = list(frame.trait_cols)
    else:
        _validate_trait_subset(
            frame, params.trait_columns, params.experiment, require_certified=True
        )
        trait_cols = list(params.trait_columns)
    selected = frame.df[trait_cols]

    # Defense-in-depth: the certified-clean set must be finite, so the delegate's internal
    # dropna() never silently loses a certified sample. isna() alone misses ±inf (which
    # dropna() also keeps), so it would poison standardization/eigendecomposition — check
    # full finiteness. A mis-reporting reader is the only way this fires.
    if not np.isfinite(selected.to_numpy(dtype=float)).all():
        raise BloomMCPError(
            code="assumption_violated",
            message=(
                "The cleaned experiment carries non-finite values (NaN or ±inf) in its "
                "certified trait columns."
            ),
            remedy="Re-run qc_clean to produce a finite-valued cleaned version, then retry.",
        )

    # Delegate ALL PCA. The delegate *raises* ValueError on degenerate input (< 2 samples,
    # empty, no non-constant trait) — map it to a self-correctable error rather than letting
    # it fall through to the contract's opaque internal_error.
    try:
        result_dict = perform_pca_analysis(
            selected,
            standardize=params.standardize,
            explained_variance_threshold=params.explained_variance_threshold,
            n_components=params.n_components,
        )
    except ValueError:
        # The delegate's ValueError reasons collapse to one remedy; give a fixed, actionable
        # message rather than echoing the raw exception text into the user-facing envelope
        # (it may carry backend internals — see the no-leak test).
        raise BloomMCPError(
            code="assumption_violated",
            message=(
                "PCA could not fit the selected traits — the cleaned selection is degenerate "
                "(empty, fewer than two samples, or no trait with non-zero variance)."
            ),
            remedy=(
                "Select a broader set of numeric trait columns (at least two samples and "
                "a non-constant trait), then retry."
            ),
        ) from None

    # Stamp the threshold that produced the fit so the serialized PCAResult self-describes
    # its selection rule (random_state stays None — consistent with seed=None; the delegate's
    # deterministic path does not consume one).
    # result_dict is retained in scope — all four plot-path plotters take the raw dict,
    # not the PCAResult instance (see design.md § "result_dict retained in scope").
    pca = PCAResult.from_pca_dict(
        result_dict,
        explained_variance_threshold=params.explained_variance_threshold,
    )

    # The delegate silently drops zero-variance (constant) columns before fitting. That's
    # not an inconsistency to reject (#412): n_features/feature_names below already reflect
    # the post-drop set, so the persisted loadings and the reported result agree with each
    # other. Report which certified columns were dropped rather than raising — the thin
    # wrapper's job is to surface what the delegate did, not to demand every certified column
    # survive. (Duplicate names are already rejected, so a drop here means a constant
    # certified trait, not a re-selected duplicate.)
    fitted = set(pca.feature_names)
    dropped_constant_traits = [c for c in trait_cols if str(c) not in fitted]

    # Optional plots — validate keys and generate figures BEFORE create_run so an unknown
    # key fails as invalid_input with no run committed. The try/finally wraps the whole
    # persistence region (including the tempdir) so figures are always closed even when
    # the tempdir entry or store operations fail (see design.md § "Figure/tempdir nesting").
    prov = provenance.model_copy(update={"based_on_version": frame.source})
    scores_df = pd.DataFrame(
        pca.scores, columns=[f"PC{i + 1}" for i in range(pca.n_components)]
    )
    figures: dict = {}
    try:
        if params.include_plots:
            import matplotlib

            matplotlib.use("Agg")
            validate_plot_keys(params.plots, _PCA_CATALOG_KEYS)
            calls = _pca_plot_calls(
                result_dict,
                pca,
                frame,
                params.explained_variance_threshold,
                plot_alpha=params.plot_alpha,
            )
            keys_to_generate = (
                list(params.plots)
                if params.plots is not None
                else list(_PCA_CATALOG_KEYS)
            )
            generate_figures(
                {k: calls[k] for k in keys_to_generate},
                figures,
                font_family=params.plot_font_family,
                font_size=params.plot_font_size,
            )

        with snapshot_frame(frame.df) as source_snapshot:
            run = store.create_run(
                experiment=params.experiment,
                tool_class=_TOOL_CLASS,
                provenance=prov,
                user_label=params.user_label,
                source_csv=source_snapshot,
                source=frame.resolved_source,
                recipe=frame.recipe,
            )
            _loadings_frame(pca).to_csv(run.staging_dir / _LOADINGS_NAME, index=True)
            _build_output_frame(frame, scores_df).to_csv(
                run.staging_dir / _SCORES_NAME, index=False
            )
            (run.staging_dir / _RESULT_NAME).write_text(pca.to_json())
            outputs: dict[str, str] = {
                _LOADINGS_NAME: _LOADINGS_NAME,
                _SCORES_NAME: _SCORES_NAME,
                _RESULT_NAME: _RESULT_NAME,
            }
            for name, fig in figures.items():
                rel = f"{name}.png"
                fig.savefig(run.staging_dir / rel, bbox_inches="tight")
                outputs[rel] = rel
            stored = store.commit(run, outputs)
    finally:
        close_figures(figures)

    return PCAAnalysisResult(
        experiment=params.experiment,
        source=frame.source,
        data_notes=analysis_notes(frame, warn_mixed_ages=True),
        n_samples=len(selected),
        n_features=len(pca.feature_names),
        n_components=pca.n_components,
        feature_names=list(pca.feature_names),
        explained_variance_ratio=list(pca.explained_variance_ratio),
        cumulative_variance_ratio=list(pca.cumulative_variance_ratio),
        eigenvalues=list(pca.eigenvalues),
        dropped_constant_traits=dropped_constant_traits,
        run_ref=stored.run_ref,
        version_dir=stored.version_dir,
        manifest_path=stored.manifest_path,
        outputs=dict(stored.output_keys),
        output_links=stored.output_links,
    )
