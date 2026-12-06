"""clustering — k-means / GMM / hierarchical on a cleaned experiment, delegating to sleap-roots-analyze.

The second granular **consumer** and the first **polymorphic** analysis tool (Tier 5 / #309,
fast-follow #422). It reads a *cleaned* experiment through the :class:`ExperimentReader` port
with ``require_clean=True`` and **dispatches on ``method``** to the matching tested upstream
entry point:

- ``"kmeans"`` → ``perform_kmeans_clustering`` → ``KMeansResult.from_kmeans_dict``
- ``"gmm"`` → ``perform_gmm_clustering`` → ``GMMResult.from_gmm_dict``
- ``"hierarchical"`` → ``hierarchical_cluster_labels`` → ``ClusterResult.from_hierarchical_dict``

The MCP owns no clustering math of its own and never touches the vendored ``bloom_mcp.clustering``.

**Polymorphic result, one envelope.** Each method returns a distinct typed result over the
shared ``ClusterResult`` base. Method-specific scalars: ``inertia`` for k-means; ``bic`` /
``aic`` / ``converged`` / ``covariance_type`` for GMM; ``linkage_method`` / ``distance_metric`` /
``cophenetic_correlation`` / ``cut_height`` for hierarchical.

**Stochastic (kmeans/gmm) vs deterministic (hierarchical).** k-means and GMM consume
``random_state`` — the contract resolves ``seed`` into it, forwards it to the delegate, and
records the resolved seed in provenance. Hierarchical clustering has no RNG; ``random_state``
is never forwarded and provenance records ``seed = None``, mirroring ``pca_analysis``.

**Consume, don't re-cluster raw.** The tool requires a cleaned version and restricts the
selection to the certified-clean trait set (``frame.trait_cols``) via
``_validate_trait_subset(..., require_certified=True)``, making the delegate's internal
``dropna()`` a no-op over the certified sample set. It persists a versioned run under tool
class ``clustering`` — per-sample labels **with sample identity** (``labels.csv``) and the
serialized typed result (``cluster_result.json``) — recording ``based_on_version`` = the
consumed cleaned version, and returns a cluster summary + links (never the label vector inline).

The legacy ``run_clustering_workflow`` tool and the vendored ``bloom_mcp.clustering``
module this tool once coexisted alongside were retired by ``devendor-bloommcp-analysis``.

**Optional plots (#601, reusing #426's shared helper).** ``include_plots=True`` generates
figures via the two catalog plotters in ``_clustering_plot_calls`` (``plots`` narrows the
selection; omit for both) and persists them as additional ``*.png`` entries in the existing
``outputs`` field — no new result field. Both catalog keys work identically regardless of
``method``: ``create_cluster_scatter_pca`` needs a PCA projection, but
``hierarchical_cluster_labels`` (unlike ``perform_kmeans_clustering``/
``perform_gmm_clustering``) does not return the ``data_processed`` array the plotter falls
back to when no ``pca_result`` is supplied — so this tool always computes its own, via an
internal, non-persisted ``perform_pca_analysis`` call over the same certified-clean trait
selection already used for clustering (mirrors ``umap_analysis``'s
``create_umap_colored_by_top_traits`` precedent; never committed as its own versioned run).
Figure construction is delegated entirely to ``bloom_mcp.tools._plots`` (validate/generate/
close), reused verbatim with no modification. This module's own top-level
``sleap_roots_analyze`` import already pulls in ``matplotlib`` transitively (via that
package's ``cluster_visualization`` submodule) — the same as ``pca_analysis``/
``umap_analysis`` — so the lazy plotter import inside ``_clustering_plot_calls`` avoids a
*second*, redundant import on the ``include_plots=True`` path, but does not itself keep
matplotlib out of ``sys.modules`` on the default path; no Tier-0 import-clean guarantee is
claimed here.

**Optional font-style override (#680).** ``plot_font_family``/``plot_font_size`` are forwarded
into the ``_plots.generate_figures`` call above — the same shared helper, reused with no
change — which applies them uniformly to every generated figure's title, axis labels, tick
labels, standalone annotation text (e.g. ``create_cluster_size_barplot``'s per-bar sample
counts), figure-level text, and legend text/title before it is persisted. Both default to
``None`` (no override, identical to pre-#680 styling) and are ignored when
``include_plots=False``. An unresolvable family is not rejected: matplotlib falls back at
render, so provenance records the family *requested*, not the one drawn.

``plot_cmap``/``plot_point_size``/``plot_alpha`` (#662, on ``pca_analysis``/``umap_analysis``)
are deliberately **not** offered here — the omission is not an oversight. The upstream
plotters expose no such kwargs: ``create_cluster_scatter_pca(cluster_result, pca_result,
highlight_indices, figsize, title)`` and ``create_cluster_size_barplot(cluster_labels,
n_clusters, figsize)`` hardcode ``plt.cm.tab10``, ``alpha=0.6, s=50`` and ``alpha=0.7``
internally. Exposing them needs an upstream ``sleap-roots-analyze`` change, not a bloommcp one.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from sleap_roots_analyze import (
    ClusterResult,
    GMMResult,
    KMeansResult,
    hierarchical_cluster_labels,
    perform_gmm_clustering,
    perform_kmeans_clustering,
)

from bloom_mcp.contract import BloomMCPError, OutputLink, Provenance, as_mcp_tool
from bloom_mcp.data_access import (
    CleanedVersionRequiredError,
    ExperimentFrame,
    ExperimentReadError,
)
from bloom_mcp.result_store import CommitFailedError, ManifestReadError
from bloom_mcp.data_access.recipe_notes import analysis_notes
from bloom_mcp.tools import _ports
from bloom_mcp.tools._plots import (
    MAX_PLOT_FONT_SIZE,
    check_plot_style_ceiling,
    close_figures,
    generate_figures,
    validate_plot_keys,
)
from bloom_mcp.tools._qc_shared import _finite_or_none, _validate_trait_subset

logger = logging.getLogger(__name__)

_TOOL_CLASS = "clustering"
_LABELS_NAME = "labels.csv"
_RESULT_NAME = "cluster_result.json"
# Transient snapshot for input_sha256 only — intentionally not committed as an artifact.
_INPUT_SNAPSHOT_NAME = "input.csv"

# Valid plot keys — two upstream plotters, uniform across all three methods (see the
# module docstring's "Optional plots" section for why create_cluster_scatter_pca always
# computes its own PCA projection rather than relying on the raw result_dict).
_CLUSTERING_CATALOG_KEYS: frozenset[str] = frozenset(
    {"create_cluster_scatter_pca", "create_cluster_size_barplot"}
)


class ClusteringParams(BaseModel):
    """Inputs for ``clustering``. Stochastic: the resolved ``seed`` drives the fit."""

    experiment: str = Field(
        ...,
        description="Experiment identifier (from list_available_experiments) "
        "to cluster. Must have a cleaned version "
        "produced by qc_clean; clustering consumes it (require_clean). Resolves the most "
        "recent outlier trim when one exists for the experiment, not merely the most "
        "recent clean.",
    )
    version: str | None = Field(
        default=None,
        description="Pin clustering to a specific committed cleaned version "
        "(e.g. 'v2'; see list_existing_analyses). Omit to use the latest "
        "cleaned version, same as today.",
    )
    method: Literal["kmeans", "gmm", "hierarchical"] = Field(
        default="kmeans",
        description="Clustering algorithm. 'kmeans' (default) or 'hierarchical' use "
        "n_clusters/max_clusters; 'gmm' uses n_components/max_components/covariance_type. "
        "Set only the controls for the chosen method.",
    )
    trait_columns: list[str] | None = Field(
        default=None,
        description="Subset of cleaned trait columns to cluster on; omit to use all "
        "certified-clean traits. Each must be a cleaned trait column of the experiment. "
        "Pass at least one column with no duplicates (an empty list is rejected).",
    )
    standardize: bool = Field(
        default=True,
        description="Z-score each trait before clustering (matches the recorded snapshot).",
    )
    seed: int = Field(
        default=42,
        ge=0,
        description="Random seed for stochastic methods (kmeans/gmm). Ignored for "
        "hierarchical (deterministic); provenance records seed=None for hierarchical.",
    )
    n_clusters: int | None = Field(
        default=None,
        ge=2,
        description="kmeans/hierarchical: fixed number of clusters; omit to auto-select "
        "up to max_clusters. Do not set for gmm.",
    )
    max_clusters: int | None = Field(
        default=None,
        ge=2,
        description="kmeans/hierarchical: upper bound for automatic cluster-count selection "
        "(default 10). Do not set for gmm.",
    )
    n_components: int | None = Field(
        default=None,
        ge=1,
        description="gmm only: fixed number of mixture components; omit to auto-select up to "
        "max_components by BIC (may select 1 on weakly-clustered data). Do not set for kmeans.",
    )
    max_components: int | None = Field(
        default=None,
        ge=1,
        description="gmm only: upper bound for automatic component-count selection "
        "(default 5). Do not set for kmeans.",
    )
    covariance_type: Literal["full", "tied", "diag", "spherical"] | None = Field(
        default=None,
        description="gmm only: covariance form (default 'full'). Do not set for kmeans.",
    )
    linkage_method: Literal["ward", "complete", "average", "single"] | None = Field(
        default=None,
        description="hierarchical only: linkage criterion (default 'ward'). "
        "One of 'ward', 'complete', 'average', 'single'. Do not set for kmeans/gmm.",
    )
    distance_metric: str | None = Field(
        default=None,
        description="hierarchical only: distance metric passed to scipy pdist "
        "(default 'euclidean'). Note: 'ward' linkage only works with 'euclidean'. "
        "Do not set for kmeans/gmm.",
    )
    optimization_method: Literal["silhouette", "calinski", "davies_bouldin"] | None = (
        Field(
            default=None,
            description="hierarchical only: metric used for automatic cluster-count selection "
            "when n_clusters is omitted. One of 'silhouette' (default), 'calinski', or "
            "'davies_bouldin'. Do not set for kmeans/gmm.",
        )
    )
    user_label: str | None = Field(
        default=None,
        description="Optional slug appended to the version directory name.",
    )
    include_plots: bool = Field(
        default=False,
        description="If true, generate and persist clustering plots as run artifacts. "
        "Returned as additional entries in outputs (object-key links). When false "
        "(default), no figures are generated (though matplotlib may already be resident "
        "in the process via this module's own sleap_roots_analyze import — see the "
        "module docstring; this flag does not control that).",
    )
    plots: list[str] | None = Field(
        default=None,
        description="Subset of plot keys to generate; omit (None) to generate both "
        "available plots when include_plots=True. Ignored when include_plots=False. "
        "Valid keys: create_cluster_scatter_pca, create_cluster_size_barplot. Both work "
        "identically regardless of method.",
    )
    # plot_font_size's ceiling (#721) lives in bloom_mcp.tools._plots as MAX_PLOT_FONT_SIZE —
    # shared with pca_analysis.py/umap_analysis.py so the three tools can't silently desync
    # on the same value.
    plot_font_family: str | None = Field(
        default=None,
        description="Font family override (e.g. 'serif', 'DejaVu Sans') applied to every "
        "text element (title, axis labels, tick labels, annotations, legend text/title) "
        "on each generated plot. Omit for each plot's default matplotlib styling. Ignored "
        "when include_plots=False. An unrecognized family name is not rejected — it "
        "silently falls back to matplotlib's default font rather than erroring, so a "
        "typo won't surface as invalid_input. Provenance records the family you "
        "requested, not the one matplotlib resolved it to.",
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


class ClusteringResult(BaseModel):
    """A cluster summary + links to the persisted run (no label vector inline).

    The common ``ClusterResult`` fields are always present; the method-specific scalars are
    mutually exclusive — ``inertia`` for k-means, ``bic`` / ``aic`` / ``converged`` /
    ``covariance_type`` for GMM.
    """

    experiment: str
    source: str
    method: str
    n_samples: int
    n_features: int
    n_clusters: int
    cluster_sizes: list[int]
    silhouette_score: float
    davies_bouldin_score: float
    calinski_harabasz_score: float
    feature_names: list[str]
    # method-specific (mutually exclusive by method)
    inertia: float | None = None  # kmeans only
    bic: float | None = None  # gmm only
    aic: float | None = None  # gmm only
    converged: bool | None = None  # gmm only
    covariance_type: str | None = None  # gmm only
    linkage_method: str | None = None  # hierarchical only
    distance_metric: str | None = None  # hierarchical only
    cophenetic_correlation: float | None = None  # hierarchical only
    cut_height: float | None = None  # hierarchical only
    warnings: list[str] = Field(
        default_factory=list,
        description="Advisory messages (empty on a normal run). Non-empty when the tool surfaces "
        "a scientifically-notable outcome — e.g. GMM auto-selected a single component on data "
        "that may not have separable cluster structure.",
    )
    run_ref: str
    version_dir: str
    manifest_path: str
    outputs: dict[str, str]
    output_links: dict[str, OutputLink] = Field(default_factory=dict)
    data_notes: list[str] = Field(
        default_factory=list,
        description="Remarks about the input data: a warning when it spans more "
        "than one plant age, or a cleaned version made before recipe-based loads.",
    )


def _reject_wrong_method_controls(params: ClusteringParams) -> None:
    """Reject a cluster-count control set for the other method (mirrors remove_outliers).

    Silently ignoring the other method's control (``n_components``/``max_components``/
    ``covariance_type`` on a k-means call, or ``n_clusters``/``max_clusters`` on GMM) would let
    a caller think a control took effect when it did not — and it would still land in
    ``provenance.params``, so the recorded run would claim a control that had no effect. Every
    per-method control (including the ``max_*`` bounds) is ``None``-defaulted and resolved
    internally, so an explicitly-set cross-method control is detectable here and surfaces as a
    fixable ``invalid_input`` naming the mismatch.
    """
    _hierarchical_only = (
        ("linkage_method", params.linkage_method),
        ("distance_metric", params.distance_metric),
        ("optimization_method", params.optimization_method),
    )
    _gmm_only = (
        ("n_components", params.n_components),
        ("max_components", params.max_components),
        ("covariance_type", params.covariance_type),
    )
    _kmeans_gmm_shared = (
        ("n_clusters", params.n_clusters),
        ("max_clusters", params.max_clusters),
    )
    if params.method == "kmeans":
        wrong = [n for n, v in (*_gmm_only, *_hierarchical_only) if v is not None]
    elif params.method == "gmm":
        wrong = [
            n for n, v in (*_kmeans_gmm_shared, *_hierarchical_only) if v is not None
        ]
    else:  # hierarchical
        wrong = [n for n, v in _gmm_only if v is not None]
    if wrong:
        raise BloomMCPError(
            code="invalid_input",
            message=(
                f"{', '.join(wrong)} {'is' if len(wrong) == 1 else 'are'} not a control for "
                f"method={params.method!r}."
            ),
            remedy=(
                "Use n_clusters/max_clusters for method='kmeans'/'hierarchical'; "
                "n_components/max_components/covariance_type for method='gmm'; "
                "linkage_method/distance_metric/optimization_method for method='hierarchical'."
            ),
        )


def _labels_frame(result, frame: ExperimentFrame) -> pd.DataFrame:
    """Per-sample cluster labels carrying sample identity for traceability.

    Prepends the frame's ``metadata_cols`` (e.g. Barcode/Genotype/Replicate) so a label row
    maps back to its plant by a shared key rather than fragile positional alignment — mirroring
    ``pca_analysis``'s ``scores.csv``. Sound *because* the finite-guard makes the delegate's
    internal ``dropna()`` a no-op, so ``result.cluster_labels`` is row-aligned with ``frame.df``.
    """
    labels = pd.DataFrame({"cluster": [int(c) for c in result.cluster_labels]})
    if not frame.metadata_cols:
        return labels
    identity = frame.df[frame.metadata_cols].reset_index(drop=True)
    return pd.concat([identity, labels], axis=1)


def _gmm_selected_scores(
    params: ClusteringParams, result, result_dict: dict
) -> tuple[float, float]:
    """Return the (bic, aic) of the *selected* GMM model — working around an upstream bug.

    **Upstream bug (sleap-roots-analyze 0.1.0a4):** on the GMM **auto-select** path
    (``n_components`` omitted), ``perform_gmm_clustering`` scores candidates 1..max by BIC, re-fits
    the winner, but returns the scalar ``bic``/``aic`` of the **last candidate tested** rather than
    the selected one (``bic_scores[-1]`` is never replaced after the re-fit). ``GMMResult`` is a
    blind pass-through, so ``result.bic``/``result.aic`` are then inconsistent with the reported
    cluster assignments (e.g. selected n=1 but reported n=5's BIC — even flipping sign). The
    per-candidate ``bic_scores``/``aic_scores`` arrays (candidate index i → ``n_components`` i+1)
    ARE correct, so recover the selected model's scores from them.

    The **fixed-n** path is already correct upstream (single-element score arrays), so only correct
    when we auto-selected AND the arrays line up; otherwise fall through to the pass-through value.
    Forward-compatible: once upstream fixes it, ``bic_scores[idx]`` equals the corrected scalar, so
    this is a no-op. **Re-verified on the 0.1.0a5 bump — bug still present** (clustering.py:439
    returns ``bic_scores[-1]``, not the selected model's score). Drop on the 0.1.0a6 bump.
    """
    bic, aic = float(result.bic), float(result.aic)
    if params.n_components is None:
        bic_scores = result_dict.get("bic_scores") or []
        aic_scores = result_dict.get("aic_scores") or []
        idx = int(result.n_clusters) - 1  # candidate i holds n_components = i + 1
        if 0 <= idx < len(bic_scores) and 0 <= idx < len(aic_scores):
            bic, aic = float(bic_scores[idx]), float(aic_scores[idx])
    return bic, aic


def _compute_scatter_pca(
    frame: ExperimentFrame, trait_cols: list[str], *, standardize: bool
) -> dict:
    """Run the internal, non-persisted PCA projection ``create_cluster_scatter_pca``
    needs, over the exact same certified-clean trait selection already used for
    clustering — sidestepping the raw ``result_dict``'s ``data_processed`` key, which
    ``hierarchical_cluster_labels`` does not return (unlike
    ``perform_kmeans_clustering``/``perform_gmm_clustering``). This keeps the catalog key
    usable identically for all three methods. ``standardize`` is forwarded from
    ``params.standardize`` so the plotted projection is computed in the same coordinate
    space actually clustered — passing the delegate's own default here instead would
    silently re-standardize (or fail to) a selection the caller explicitly asked to
    cluster on raw (or standardized) values, making the plot geometry disagree with the
    real fit.

    Called by the tool body *before* ``generate_figures`` runs (#721 PR review — same
    fix as ``umap_analysis._compute_top_traits_pca``) — not lazily from inside the plot
    callable itself — specifically so this real PCA fit executes outside
    ``FIGURE_REGISTRY_LOCK``'s held window. That lock only needs to cover the actual
    matplotlib rendering call; holding it for an unrelated PCA fit too would needlessly
    block every other concurrent plot-generating call for longer than the rendering
    itself takes.
    """
    from sleap_roots_analyze import perform_pca_analysis

    try:
        return perform_pca_analysis(frame.df[trait_cols], standardize=standardize)
    except (ValueError, np.linalg.LinAlgError) as exc:
        logger.debug(
            "internal perform_pca_analysis call for create_cluster_scatter_pca "
            "failed, translating to assumption_violated: %s: %s",
            type(exc).__name__,
            exc,
        )
        raise BloomMCPError(
            code="assumption_violated",
            message=(
                "Could not compute the PCA projection for "
                "create_cluster_scatter_pca — the certified-clean trait selection "
                "is degenerate for PCA."
            ),
            remedy=(
                "Select a broader set of numeric trait columns, or omit "
                "create_cluster_scatter_pca from plots, then retry."
            ),
        ) from None


def _clustering_plot_calls(
    result_dict: dict,
    result: ClusterResult,
    *,
    scatter_pca_result_dict: dict | None,
) -> dict:
    """Return zero-arg callables for each catalog plot key, lazily importing plotters.

    Plotters are imported here (not at module level) to avoid a second, redundant import
    on the ``include_plots=True`` path — this does NOT keep matplotlib out of
    ``sys.modules`` on the default path (see the module docstring).

    ``scatter_pca_result_dict`` must already be the *computed* result of
    ``_compute_scatter_pca`` (or ``None`` if the caller knows
    ``create_cluster_scatter_pca`` won't be generated) — this function no longer runs
    that PCA fit itself, so the callable it returns for that key only ever does
    matplotlib rendering, never a fit (see ``_compute_scatter_pca``'s docstring).
    """
    from sleap_roots_analyze import (
        create_cluster_scatter_pca,
        create_cluster_size_barplot,
    )

    return {
        "create_cluster_scatter_pca": lambda: create_cluster_scatter_pca(
            result_dict, pca_result=scatter_pca_result_dict
        ),
        "create_cluster_size_barplot": lambda: create_cluster_size_barplot(
            np.asarray(result_dict["cluster_labels"]), int(result.n_clusters)
        ),
    }


@as_mcp_tool(
    input_model=ClusteringParams,
    output_model=ClusteringResult,
    errors=(ExperimentReadError, CommitFailedError, ManifestReadError),
)
def clustering(
    params: ClusteringParams, *, random_state: int, provenance: Provenance
) -> ClusteringResult:
    """Cluster a cleaned ``experiment`` via k-means / GMM and persist a versioned run."""
    reader = _ports.reader()
    store = _ports.store()

    # Validate method-control conflicts before any I/O — a cross-method control (e.g.
    # n_components on a kmeans call) should be rejected immediately, not after a full
    # Supabase read.
    _reject_wrong_method_controls(params)

    # plot_font_size ceiling (#721): checked here, before any I/O — the field is derived
    # entirely from the request, not from the loaded experiment, so there's no reason to pay
    # for reader.load_experiment before rejecting a bad one. Not a Pydantic
    # Field(gt=0, le=...) constraint: a Field violation is mapped by the contract layer's
    # BloomMCPError.from_input_validation into a generic message naming only the field and
    # error type, never the submitted value or the ceiling — see check_plot_style_ceiling's
    # own docstring.
    #
    # Placement differs from pca_analysis/umap_analysis, which put this first in the body
    # (#680). Here it is second, after the method-control guard above, with two deliberate
    # error-precedence consequences: a request wrong on both axes reports the cross-method
    # control (the more structural error, and the one this file's existing tests pin), and
    # this check now precedes validate_plot_keys — which runs on the plots path below,
    # *after* the experiment read — so a request carrying both a bad plot key and an
    # out-of-range font size reports the font size, without paying for the read.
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
                f"No cleaned version of {params.experiment!r} exists; clustering requires "
                f"a cleaned input."
            ),
            remedy=f"Run qc_clean on {params.experiment!r} first, then retry clustering.",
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
    # dropna() also keeps), so check full finiteness. A mis-reporting reader is the only way
    # this fires.
    if not np.isfinite(selected.to_numpy(dtype=float)).all():
        raise BloomMCPError(
            code="assumption_violated",
            message=(
                "The cleaned experiment carries non-finite values (NaN or ±inf) in its "
                "certified trait columns."
            ),
            remedy="Re-run qc_clean to produce a finite-valued cleaned version, then retry.",
        )

    # Pre-dispatch parameter-compatibility guard for hierarchical: scipy raises a
    # ValueError("Ward's method only works with Euclidean distance") which would be caught
    # below and re-raised as the misleading "degenerate data" assumption_violated. Catch it
    # here so the remedy names the actual problem (parameter mismatch, not data quality).
    if params.method == "hierarchical":
        effective_linkage = params.linkage_method or "ward"
        effective_metric = params.distance_metric or "euclidean"
        if effective_linkage == "ward" and effective_metric != "euclidean":
            raise BloomMCPError(
                code="invalid_input",
                message=(
                    f"linkage_method='ward' requires distance_metric='euclidean'; "
                    f"got distance_metric={effective_metric!r}."
                ),
                remedy=(
                    "Either keep the default 'ward'/'euclidean' pair, or switch to "
                    "a non-ward linkage (e.g. 'complete', 'average', 'single') to "
                    "use a different distance metric."
                ),
            )

    # Delegate ALL clustering, dispatching on method. The delegates *raise* on degenerate
    # input: ValueError (fewer samples than requested clusters / too few for the method) and
    # RuntimeError ("clustering failed: No numeric columns with non-zero variance" when the
    # whole selection is constant). Map both to a self-correctable assumption_violated rather
    # than letting them fall through to the contract's opaque internal_error, and never echo
    # the raw exception text (it may carry backend internals — see the no-leak test).
    try:
        if params.method == "kmeans":
            result_dict = perform_kmeans_clustering(
                selected,
                n_clusters=params.n_clusters,
                max_clusters=params.max_clusters or 10,
                standardize=params.standardize,
                random_state=random_state,
            )
            result = KMeansResult.from_kmeans_dict(
                result_dict, random_state=random_state
            )
        elif params.method == "gmm":
            result_dict = perform_gmm_clustering(
                selected,
                n_components=params.n_components,
                max_components=params.max_components or 5,
                covariance_type=params.covariance_type or "full",
                standardize=params.standardize,
                random_state=random_state,
            )
            result = GMMResult.from_gmm_dict(result_dict, random_state=random_state)
        else:  # hierarchical
            result_dict = hierarchical_cluster_labels(
                selected,
                n_clusters=params.n_clusters,
                method=params.linkage_method or "ward",
                metric=params.distance_metric or "euclidean",
                standardize=params.standardize,
                optimization_method=params.optimization_method or "silhouette",
                max_clusters=params.max_clusters or 10,
            )
            result = ClusterResult.from_hierarchical_dict(result_dict)
    except (ValueError, RuntimeError):
        raise BloomMCPError(
            code="assumption_violated",
            message=(
                "Clustering could not fit the selected traits — the cleaned selection is "
                "degenerate (no trait with non-zero variance, fewer samples than the "
                "requested clusters, or too few samples for the method)."
            ),
            remedy=(
                "Select a broader set of varying numeric trait columns, or reduce "
                "n_clusters / n_components, then retry."
            ),
        ) from None

    # The finite-guard makes the delegate's dropna() a no-op, so labels are row-aligned with
    # the cleaned frame — but the labels.csv identity stitch is positional, so a delegate that
    # *reordered* (not just dropped) rows would mis-map labels to plants without shrinking the
    # count. The delegate reports data_indices = the surviving rows' ORIGINAL index labels
    # (df.index after its internal dropna()), NOT positional integers — so compare against
    # frame.df.index, which is exact whether or not the index is contiguous (a non-RangeIndex
    # frame from a future reader would false-reject against range(n)). Equal iff every row
    # survived in original order; a drop drops a label, a reorder permutes them. Fall back to
    # the length floor when the delegate omits data_indices.
    n_rows = len(frame.df)
    data_indices = result_dict.get("data_indices")
    if data_indices is not None:
        row_aligned = list(data_indices) == list(frame.df.index)
    else:
        row_aligned = len(result.cluster_labels) == n_rows
    if not row_aligned:
        raise BloomMCPError(
            code="assumption_violated",
            message=(
                "Clustering dropped or reordered samples from the certified-clean input; "
                "labels cannot be traced back to plants."
            ),
            remedy="Re-run qc_clean to produce a finite-valued cleaned version, then retry.",
        )

    if params.method == "kmeans":
        method_scalars: dict[str, object] = {"inertia": float(result.inertia)}
    elif params.method == "gmm":
        bic, aic = _gmm_selected_scores(params, result, result_dict)
        method_scalars = {
            "bic": bic,
            "aic": aic,
            "converged": bool(result.converged),
            "covariance_type": str(result.covariance_type),
        }
    else:  # hierarchical
        coph = float(result.cophenetic_correlation)
        cut = float(result.cut_height)
        method_scalars = {
            "linkage_method": str(result.linkage_method),
            "distance_metric": str(result.distance_metric),
            # NaN arises when all pairwise distances are 0 (all-identical data) giving a
            # 0/0 cophenet correlation or undefined cut height; convert to None so
            # to_json(allow_nan=False) doesn't raise after the run is already committed.
            "cophenetic_correlation": _finite_or_none(coph),
            "cut_height": _finite_or_none(cut),
        }

    tool_warnings: list[str] = []
    if (
        params.method == "gmm"
        and int(result.n_clusters) == 1
        and params.n_components is None
    ):
        tool_warnings.append(
            "GMM auto-selected a single component — the data may not have separable cluster "
            "structure. Consider inspecting trait distributions or increasing max_components "
            "before interpreting this result."
        )
    if params.method == "hierarchical" and params.seed != 42:
        tool_warnings.append(
            f"seed={params.seed} was provided but is ignored for hierarchical clustering "
            f"(deterministic); provenance records seed=None."
        )

    # Persist a versioned run. For hierarchical (deterministic, no RNG), override seed=None
    # in the stamped provenance — the contract resolved params.seed but we never consumed it.
    prov_update: dict[str, object] = {"based_on_version": frame.source}
    if params.method == "hierarchical":
        prov_update["seed"] = None
    prov = provenance.model_copy(update=prov_update)

    # Optional plots — validate keys and generate figures BEFORE create_run so an unknown
    # key fails as invalid_input with no run committed. The try/finally wraps the whole
    # persistence region (including the tempdir) so figures are always closed even when
    # the tempdir entry or store operations fail (mirrors pca_analysis/umap_analysis).
    figures: dict = {}
    try:
        if params.include_plots:
            import matplotlib

            matplotlib.use("Agg")
            validate_plot_keys(params.plots, _CLUSTERING_CATALOG_KEYS)
            keys_to_generate = (
                list(params.plots)
                if params.plots is not None
                else sorted(_CLUSTERING_CATALOG_KEYS)
            )
            # Computed here, before _clustering_plot_calls/generate_figures, and only
            # when actually needed — not lazily inside the plot callable itself — so
            # this real PCA fit runs outside FIGURE_REGISTRY_LOCK's held window (#721 PR
            # review; see _compute_scatter_pca's docstring).
            scatter_pca_result_dict = (
                _compute_scatter_pca(frame, trait_cols, standardize=params.standardize)
                if "create_cluster_scatter_pca" in keys_to_generate
                else None
            )
            calls = _clustering_plot_calls(
                result_dict,
                result,
                scatter_pca_result_dict=scatter_pca_result_dict,
            )
            generate_figures(
                {k: calls[k] for k in keys_to_generate},
                figures,
                font_family=params.plot_font_family,
                font_size=params.plot_font_size,
            )

        with tempfile.TemporaryDirectory(prefix="clustering_input_") as _tmp:
            source_snapshot = Path(_tmp) / _INPUT_SNAPSHOT_NAME
            frame.df.to_csv(source_snapshot, index=False)
            run = store.create_run(
                experiment=params.experiment,
                tool_class=_TOOL_CLASS,
                provenance=prov,
                user_label=params.user_label,
                source_csv=source_snapshot,
                source=frame.resolved_source,
                recipe=frame.recipe,
            )
            _labels_frame(result, frame).to_csv(
                run.staging_dir / _LABELS_NAME, index=False
            )
            (run.staging_dir / _RESULT_NAME).write_text(result.to_json())
            outputs: dict[str, str] = {
                _LABELS_NAME: _LABELS_NAME,
                _RESULT_NAME: _RESULT_NAME,
            }
            for name, fig in figures.items():
                rel = f"{name}.png"
                fig.savefig(run.staging_dir / rel, bbox_inches="tight")
                outputs[rel] = rel
            stored = store.commit(run, outputs)
    finally:
        close_figures(figures)

    return ClusteringResult(
        experiment=params.experiment,
        source=frame.source,
        data_notes=analysis_notes(frame, warn_mixed_ages=True),
        method=params.method,
        n_samples=len(selected),
        n_features=len(result.feature_names),
        n_clusters=int(result.n_clusters),
        cluster_sizes=[int(s) for s in result.cluster_sizes],
        silhouette_score=float(result.silhouette_score),
        davies_bouldin_score=float(result.davies_bouldin_score),
        calinski_harabasz_score=float(result.calinski_harabasz_score),
        feature_names=list(result.feature_names),
        run_ref=stored.run_ref,
        version_dir=stored.version_dir,
        manifest_path=stored.manifest_path,
        outputs=dict(stored.output_keys),
        output_links=stored.output_links,
        warnings=tool_warnings,
        **method_scalars,
    )
