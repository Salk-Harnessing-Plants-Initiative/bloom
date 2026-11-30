"""Supabase-backed :class:`ExperimentReader` — wraps the deployed read path.

Cleaned-output tiers (versioned ``qc_<stem>`` manifests, then the legacy
un-versioned cleaned CSV) are unchanged, resolved via
``experiment_utils._resolve_versioned_cleaned`` directly — that helper's own
docstring already documents it as backend-agnostic (``o_dir`` is accepted for
signature compatibility but ignored), so reusing it here (rather than the
higher-level ``load_experiment_data``, whose raw-tier branch this class no
longer wants) does not duplicate its manifest-resolution logic.

The **raw** tier queries Bloom's Postgres tables directly (Tier 2 of
bloommcp's data-access roadmap, `bloom#551`) instead of reading a local
``BLOOM_TRAITS_DIR`` CSV: ``name`` is parsed as ``str(experiment_id)`` — DB-only,
no local-disk fallback (bloom#551's Decision D1). Every raw read ties to one
trait recipe, or to one source when ``source_id``/``run_id`` is given, so no
frame mixes recipes (bloom#936; see ``recipe_resolution``). Trait rows arrive in
scan batches and are pivoted as they arrive (see ``trait_pivot``). A pivot that
would collide two plants under one ``sample_id`` is a structured error, not a
silent merge (Decision D5).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import pandas as pd

from bloom_mcp import experiment_utils as _eu
from bloom_mcp import supabase_client as _sc
from bloom_mcp.experiment_utils import detect_columns

from .ports import (
    AmbiguousRunIdError,
    AmbiguousSourceSelectionError,
    CleanedVersionRequiredError,
    ExperimentFrame,
    ExperimentNotFoundError,
    ExperimentReadError,
    ExperimentSummary,
    RecipeFrame,
    SourceInfo,
    SourcePinNotFoundError,
)
from .cleaned_recipe import cleaned_recipe
from .experiment_listing import list_cyl_experiments
from .recipe_resolution import (
    RecipeSummary,
    choose_recipe,
    experiment_scans,
    scans_at_age,
    summarise_recipes,
)
from .trait_pivot import (
    METADATA_COLS,
    PivotedBatch,
    combine,
    pivot_batch,
    plant_ages,
)

logger = logging.getLogger(__name__)

# genotype + sample_id + the metadata columns, before any trait columns are added —
# used to report `total_columns` in a list_experiments() summary.
_FIXED_COLUMN_COUNT = 2 + len(METADATA_COLS)
# Scans per get_experiment_traits call: keeps each call under bloom_agent's 15 s
# statement_timeout on experiment 1 (~1,035 trait rows per scan).
TRAIT_READ_SCAN_BATCH = 250

# RPC/table names, named once so a rename or typo is a single-line fix.
_RPC_GET_EXPERIMENT_TRAITS = "get_experiment_traits"
_RPC_GET_EXPERIMENT_SUMMARY_COUNTS = "get_experiment_summary_counts"
_RPC_LIST_EXPERIMENT_TRAIT_SOURCES = "list_experiment_trait_sources"
_TABLE_CYL_EXPERIMENTS = "cyl_experiments"


class SupabaseReader:
    """Reads experiment inputs via versioned-cleaned Storage + a DB-direct raw tier."""

    def load_experiment(
        self,
        name: str,
        *,
        version: str = "latest",
        require_clean: bool = False,
        source_id: Optional[int] = None,
        run_id: Optional[str] = None,
        recipe_key: Optional[str] = None,
        plant_age_days: Optional[int] = None,
    ) -> ExperimentFrame:
        pins = [p for p in (source_id, run_id, recipe_key) if p is not None]
        if len(pins) > 1:
            raise AmbiguousSourceSelectionError(
                "recipe_key, source_id and run_id are mutually exclusive; "
                "supply at most one."
            )
        raw_only = pins or plant_age_days is not None

        stem = Path(name).stem
        if version != "raw":
            cleaned_path, source_label, error = _eu._resolve_versioned_cleaned(
                _eu.OUTPUT_DIR, stem, version
            )
            if error:
                # `error` is the deployed loader's raw string, which can name a
                # storage path — do NOT surface it. Raise a caller-safe message.
                raise ExperimentNotFoundError(
                    f"Version {version!r} not found for experiment {name!r}."
                )
            if cleaned_path is not None:
                if raw_only:
                    # A pin or age only applies to the DB-backed raw tier.
                    # Silently returning the cleaned frame here would let a
                    # caller believe it was honored when it never was -- pass
                    # version="raw" to force the raw tier instead.
                    raise AmbiguousSourceSelectionError(
                        f"recipe_key/source_id/run_id/plant_age_days cannot be "
                        f"honored: a cleaned version ({source_label}) resolved "
                        f"for {name!r} before any database read; pass "
                        "version='raw' to force the raw tier instead."
                    )
                df = pd.read_csv(cleaned_path)
                config = detect_columns(df)
                recipe, notes = cleaned_recipe(stem, source_label)
                return ExperimentFrame(
                    df=df,
                    trait_cols=config["trait_cols"],
                    metadata_cols=config["metadata_cols"],
                    genotype_col=config["genotype_col"],
                    replicate_col=config["replicate_col"],
                    sample_id_col=config["sample_id_col"],
                    source=source_label,
                    recipe=recipe,
                    notes=notes,
                )

        if require_clean:
            if version == "raw":
                # A genuinely contradictory request, not "no cleaned version
                # exists" — version="raw" above skipped the cleaned-tier lookup
                # entirely, so telling the caller to "run the QC workflow" would
                # misdiagnose the actual problem (the two arguments disagree).
                raise CleanedVersionRequiredError(
                    f"version='raw' and require_clean=True are contradictory "
                    f"for {name!r}: version='raw' explicitly forces the raw "
                    "tier, which is never a cleaned version."
                )
            raise CleanedVersionRequiredError(
                f"No cleaned dataset found for {name!r}; run the QC workflow first."
            )

        experiment_id = _parse_experiment_id(name)
        scans = experiment_scans(experiment_id)
        if source_id is not None or run_id is not None:
            chosen = scans_at_age(scans, plant_age_days, name)
            return self._load_pinned(
                name,
                experiment_id,
                chosen,
                other_age=len(scans) - len(chosen),
                plant_age_days=plant_age_days,
                source_id=source_id,
                run_id=run_id,
            )

        choice = choose_recipe(
            experiment_id,
            name,
            scans,
            rpc=lambda fn, params: _safe_rpc(fn, params, name=name),
            recipe_key=recipe_key,
            plant_age_days=plant_age_days,
        )
        if choice is None:
            if not self._experiment_exists(experiment_id):
                raise ExperimentNotFoundError(
                    f"Experiment {name!r} could not be resolved."
                )
            return combine([], name, source=None, recipe=None)
        batches = _read_batches(
            name,
            {
                "experiment_id_": experiment_id,
                "source_id_": None,
                "run_id_": None,
                "recipe_key_": choice.recipe.recipe_key,
            },
            choice.scan_ids,
        )
        return combine(batches, name, source=None, recipe=choice.recipe)

    def _load_pinned(
        self,
        name: str,
        experiment_id: int,
        scans,
        *,
        other_age: int,
        plant_age_days: Optional[int],
        source_id: Optional[int],
        run_id: Optional[str],
    ) -> ExperimentFrame:
        """A ``source_id``/``run_id`` read: that one source, in scan batches."""
        source = self._resolve_from_sources(
            name, self.list_sources(name), source_id=source_id, run_id=run_id
        )
        batches = _read_batches(
            name,
            {
                "experiment_id_": experiment_id,
                "source_id_": source.source_id,
                "run_id_": None,
            },
            [int(s) for s in scans["scan_id"]],
        )
        read = (
            pd.concat([b.scans for b in batches], ignore_index=True)
            if batches
            else scans.iloc[0:0]
        )
        ages, without_age = plant_ages(read)
        recipe = RecipeFrame(
            recipe_key=None,
            recipe_kind=None,
            n_scans=len(read),
            plant_age_days=(
                plant_age_days
                if plant_age_days is not None
                else (ages[0] if len(ages) == 1 else None)
            ),
            plant_ages=ages,
            scans_without_age=without_age,
            excluded=(("other_age", other_age),) if other_age else (),
        )
        return combine(batches, name, source=source, recipe=recipe)

    def list_recipes(self, name: str) -> list[RecipeSummary]:
        """The experiment's trait recipes, scan counts and plant ages."""
        return summarise_recipes(
            _parse_experiment_id(name),
            rpc=lambda fn, params: _safe_rpc(fn, params, name=name),
        )

    def list_sources(self, name: str) -> list[SourceInfo]:
        experiment_id = _parse_experiment_id(name)
        rows = _safe_rpc(
            _RPC_LIST_EXPERIMENT_TRAIT_SOURCES,
            {"experiment_id_": experiment_id},
            name=name,
        )
        return [
            SourceInfo(
                source_id=row["source_id"],
                source_name=row.get("source_name"),
                pipeline_run_id=row.get("pipeline_run_id"),
            )
            for row in rows
        ]

    def resolve_source(
        self,
        name: str,
        *,
        source_id: Optional[int] = None,
        run_id: Optional[str] = None,
    ) -> Optional[SourceInfo]:
        # Checked before the list_sources RPC (not left to _resolve_from_sources
        # alone) so an ambiguous pin is rejected without any DB round-trip.
        if source_id is not None and run_id is not None:
            raise AmbiguousSourceSelectionError(
                "source_id and run_id are mutually exclusive; supply at most one."
            )
        return self._resolve_from_sources(
            name, self.list_sources(name), source_id=source_id, run_id=run_id
        )

    def _resolve_from_sources(
        self,
        name: str,
        sources: list[SourceInfo],
        *,
        source_id: Optional[int] = None,
        run_id: Optional[str] = None,
    ) -> Optional[SourceInfo]:
        """Resolve a pin against an already-fetched ``sources`` list.

        Shared by :meth:`resolve_source` (the public, occasional-discovery
        path — fetches its own ``sources``) and :meth:`load_experiment` (which
        passes the ``sources`` it already fetched, so a single raw read never
        calls ``list_sources`` twice).
        """
        if source_id is not None and run_id is not None:
            raise AmbiguousSourceSelectionError(
                "source_id and run_id are mutually exclusive; supply at most one."
            )

        if not sources:
            if source_id is not None or run_id is not None:
                # Distinguish "this experiment doesn't exist at all" from "it
                # exists but has no tracked sources to pin against" -- a
                # caller acting on the error (e.g. retry vs. give up) needs to
                # tell these apart programmatically, not just read the message.
                if not self._experiment_exists(_parse_experiment_id(name)):
                    raise ExperimentNotFoundError(
                        f"Experiment {name!r} could not be resolved."
                    )
                raise SourcePinNotFoundError(
                    f"No source/run matching the given pin for experiment {name!r}."
                )
            # Legacy-only data (source_id IS NULL for every trait row) — a
            # normal state, not an error; load_experiment falls back to an
            # unpinned fetch and records no source identity.
            return None

        if source_id is not None:
            match = next((s for s in sources if s.source_id == source_id), None)
            if match is None:
                raise SourcePinNotFoundError(
                    f"Source {source_id} not found for experiment {name!r}."
                )
            return match

        if run_id is not None:
            matches = [s for s in sources if s.pipeline_run_id == run_id]
            if not matches:
                raise SourcePinNotFoundError(
                    f"Run {run_id!r} not found for experiment {name!r}."
                )
            if len(matches) > 1:
                # pipeline_run_id carries no DB uniqueness constraint (only
                # idempotency_key is enforced) -- a run_id pin is not guaranteed
                # to resolve to exactly one source. Raise rather than silently
                # picking one of the matches, which would undermine "one source
                # per frame is structural, not asserted" (see module docstring).
                raise AmbiguousRunIdError(
                    f"run_id {run_id!r} matches {len(matches)} distinct sources "
                    f"for experiment {name!r}; pipeline_run_id does not "
                    "uniquely identify one."
                )
            return matches[0]

        # Unpinned: latest is the experiment-wide max source_id — resolved once
        # here and pinned explicitly by the caller, rather than ever calling
        # get_experiment_traits unpinned and trusting its per-scan `is_latest`
        # disjunction to agree across every scan (see module docstring).
        return max(sources, key=lambda s: s.source_id)

    def _experiment_exists(self, experiment_id: int) -> bool:
        try:
            client = _sc.get_postgrest_client()
            response = (
                client.table(_TABLE_CYL_EXPERIMENTS)
                .select("id")
                .eq("id", experiment_id)
                .execute()
            )
        except Exception as exc:
            raise ExperimentReadError(
                f"Could not verify experiment {experiment_id} exists: the "
                "database read failed."
            ) from exc
        return bool(response.data)

    def list_experiments(self) -> list[ExperimentSummary]:
        return list_cyl_experiments()


def _safe_rpc(function_name: str, params: dict, *, name: str) -> list[dict]:
    """Call ``supabase_client.call_rpc``, translating any failure into a
    caller-safe :class:`ExperimentReadError`.

    ``call_rpc`` itself documents that it re-raises whatever the Supabase
    client raises (a declared SQL ``RAISE EXCEPTION``, a network failure, an
    RLS denial) and leaves surfacing that as a structured error to the caller.
    A raw exception may embed backend detail (a SQL message, a connection
    string) that must never reach an agent-facing message.
    """
    try:
        return _sc.call_rpc(function_name, params)
    except Exception as exc:
        raise ExperimentReadError(
            f"Could not read {function_name} data for experiment {name!r}: "
            "the database read failed."
        ) from exc


def _parse_experiment_id(name: str) -> int:
    try:
        return int(name)
    except (TypeError, ValueError):
        raise ExperimentNotFoundError(
            f"Experiment {name!r} could not be resolved; expected a numeric "
            "experiment id."
        ) from None


def _read_batches(name: str, params: dict, scan_ids: list[int]) -> list[PivotedBatch]:
    """``get_experiment_traits`` once per batch of scans, each pivoted on arrival."""
    batches = []
    for start in range(0, len(scan_ids), TRAIT_READ_SCAN_BATCH):
        rows = _safe_rpc(
            _RPC_GET_EXPERIMENT_TRAITS,
            {**params, "scan_ids_": scan_ids[start : start + TRAIT_READ_SCAN_BATCH]},
            name=name,
        )
        if rows:
            batches.append(pivot_batch(rows, name))
    return batches


# Re-exported so consumers that need ad-hoc role detection use the same source
# of truth the adapter declares roles from.
__all__ = ["SupabaseReader", "detect_columns"]
