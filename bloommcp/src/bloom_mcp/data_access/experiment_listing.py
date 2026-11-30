"""Listing cylinder experiments with their cached plant and trait counts."""

from __future__ import annotations

import logging

from bloom_mcp import supabase_client as _sc

from .ports import ExperimentReadError, ExperimentSummary
from .trait_pivot import GENOTYPE_COL, METADATA_COLS, SAMPLE_ID_COL

logger = logging.getLogger(__name__)

_RPC_GET_EXPERIMENT_SUMMARY_COUNTS = "get_experiment_summary_counts"
TABLE_CYL_EXPERIMENTS = "cyl_experiments"
# genotype + sample_id + the metadata columns, before any trait columns are added.
_FIXED_COLUMN_COUNT = 2 + len(METADATA_COLS)


def list_cyl_experiments() -> list[ExperimentSummary]:
    """Every cylinder experiment with its plant and trait counts (one bulk call)."""
    try:
        client = _sc.get_postgrest_client()
        response = client.table(TABLE_CYL_EXPERIMENTS).select("id,name").execute()
    except Exception as exc:
        raise ExperimentReadError(
            "Could not list experiments: the database read failed."
        ) from exc

    # One bulk aggregate call covers every experiment's counts in a single
    # round trip (design.md Decision D2/D3) -- replaces the former
    # per-experiment get_experiment_traits loop, which fetched and
    # discarded a full experiment's raw trait rows 224 times on staging
    # just to compute two counts (bloom#625). A failure here has no
    # per-experiment granularity to fail-open into, so it surfaces as a
    # structured error rather than silently excluding whichever
    # experiment happened to be mid-loop (Decision D4). Not routed through
    # `supabase_reader._safe_rpc`: its `name` parameter is for a single
    # experiment's error message and has no fit for an all-experiments
    # bulk call.
    try:
        counts_rows = _sc.call_rpc(
            _RPC_GET_EXPERIMENT_SUMMARY_COUNTS,
            {"experiment_id_": None, "source_id_": None, "run_id_": None},
        )
    except Exception as exc:
        # Unlike the old per-experiment loop's per-row logger.warning below,
        # a failure here fails the whole listing (Decision D4) -- log it so
        # a total-listing failure isn't LESS observable than the partial
        # failures it replaces, even though the caller also gets the
        # chained ExperimentReadError.
        logger.warning(
            "list_experiments: %s RPC failed; the whole listing is failing "
            "(no per-experiment fallback for a bulk call).",
            _RPC_GET_EXPERIMENT_SUMMARY_COUNTS,
            exc_info=True,
        )
        raise ExperimentReadError(
            "Could not list experiments: the database read failed."
        ) from exc
    counts_by_id = {row["experiment_id"]: row for row in counts_rows}

    summaries: list[ExperimentSummary] = []
    for row in response.data:
        # The whole per-row body is one try/except -- a malformed row (a
        # missing "id" key) must exclude only this experiment from the
        # listing, not crash the entire call.
        try:
            experiment_id = row["id"]
            filename = str(experiment_id)
            # The bulk RPC only returns a row for experiments with at
            # least one matching trait row -- an experiment with none is
            # absent from counts_by_id, not zero-valued (design.md D2),
            # so a missing entry here defaults to zero rather than being
            # excluded from the listing.
            counts = counts_by_id.get(
                experiment_id,
                {"n_plants": 0, "n_traits": 0, "n_traits_updated_at": None},
            )
            summary = ExperimentSummary(
                filename=filename,
                stem=filename,
                rows=counts["n_plants"],
                total_columns=counts["n_traits"] + _FIXED_COLUMN_COUNT,
                trait_columns=counts["n_traits"],
                experiment_name=str(row.get("name") or filename),
                genotype_col=GENOTYPE_COL,
                sample_id_col=SAMPLE_ID_COL,
                trait_columns_updated_at=counts.get("n_traits_updated_at"),
            )
        except Exception:
            logger.warning(
                "list_experiments: failed to process experiment row %r; "
                "excluding it from the listing rather than failing "
                "the whole call.",
                row,
                exc_info=True,
            )
            continue
        summaries.append(summary)
    return summaries
