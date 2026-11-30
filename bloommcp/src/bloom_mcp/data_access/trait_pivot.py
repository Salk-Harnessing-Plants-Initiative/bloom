"""Long ``get_experiment_traits`` rows to one wide row per plant, batch by batch.

A raw read arrives in scan batches (see ``supabase_reader``). Each batch is pivoted on
arrival and its long rows dropped, so memory holds one batch plus the wide result.
The checks that span plants (ages, scans per plant, shared ``sample_id``) run on the
combined result, so a plant split across batches is still caught.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pandas as pd

from .ports import (
    AmbiguousSampleIdentityError,
    DuplicateTraitReadingError,
    ExperimentFrame,
    MixedPlantAgeError,
    MultipleScansPerPlantError,
    PlantAgeNotFoundError,
    RecipeFrame,
    SourceInfo,
)

GENOTYPE_COL = "genotype"
SAMPLE_ID_COL = "sample_id"
METADATA_COLS = ["wave", "plant_age_days", "date_scanned", "plant_id", "scan_id"]
_SCAN_COLS = ["scan_id", "plant_id", "plant_qr_code", "plant_age_days"]
_META_COLS = [
    "plant_id",
    "accession_name",
    "plant_qr_code",
    "wave_number",
    "plant_age_days",
    "date_scanned",
]


@dataclass
class PivotedBatch:
    """One batch: its scans, per-plant metadata, and wide trait values."""

    scans: pd.DataFrame
    meta: pd.DataFrame
    wide: pd.DataFrame


def pivot_batch(rows: list[dict], name: str) -> PivotedBatch:
    """Pivot one batch's long rows; refuses two readings of a trait on one scan."""
    long_df = pd.DataFrame(rows)
    dup = long_df.duplicated(subset=["scan_id", "trait_name"], keep=False)
    if dup.any():
        row = long_df.loc[dup].iloc[0]
        raise DuplicateTraitReadingError(
            f"trait {row['trait_name']!r} has more than one value for "
            f"plant {row['plant_qr_code']!r} in experiment {name!r} "
            "within the resolved source; the raw tier does not silently "
            "pick one."
        )
    wide = long_df.pivot_table(
        index="scan_id",
        columns="trait_name",
        values="trait_value",
        aggfunc="first",
        # Keep a trait column that is NaN for every plant in the batch.
        dropna=False,
    )
    return PivotedBatch(
        scans=long_df[_SCAN_COLS].drop_duplicates("scan_id"),
        meta=long_df.drop_duplicates("scan_id").set_index("scan_id")[_META_COLS],
        wide=wide,
    )


def check_plant_ages(scans: pd.DataFrame, name: str) -> None:
    """Refuse a plant scanned at more than one age, naming each age's plant count."""
    if scans.empty:
        return
    ages_per_plant = scans.groupby("plant_id")["plant_age_days"].nunique()
    if not (ages_per_plant > 1).any():
        return
    counts = (
        scans.drop_duplicates(["plant_id", "plant_age_days"])
        .groupby("plant_age_days")["plant_id"]
        .nunique()
    )
    listed = ", ".join(f"{int(age)} days ({n} plants)" for age, n in counts.items())
    raise MixedPlantAgeError(
        f"Plants in experiment {name!r} were scanned at more than one age: "
        f"{listed}. Pass plant_age_days to choose one."
    )


def check_one_scan_per_plant(scans: pd.DataFrame, name: str) -> None:
    """Refuse a plant with more than one scan in the frame."""
    if scans.empty:
        return
    per_plant = scans.groupby("plant_id")["scan_id"].nunique()
    many = per_plant[per_plant > 1]
    if many.empty:
        return
    qr = scans.loc[scans["plant_id"] == many.index[0], "plant_qr_code"].iloc[0]
    raise MultipleScansPerPlantError(
        f"plant {qr!r} in experiment {name!r} has {int(many.iloc[0])} distinct "
        "scans in the resolved source; multi-scan pivoting is not supported."
    )


def plant_ages(scans: pd.DataFrame) -> tuple[tuple[int, ...], int]:
    """The distinct plant ages present, and how many scans have none."""
    if scans.empty:
        return (), 0
    ages = scans["plant_age_days"]
    present = tuple(sorted(int(a) for a in ages.dropna().unique()))
    return present, int(ages.isna().sum())


def wide_at_age(
    df: pd.DataFrame,
    plant_age_days: Optional[int],
    name: str,
    *,
    plant_col: Optional[str],
) -> pd.DataFrame:
    """A wide frame (one row per scan) kept to one age; mixed ages per plant refused.

    For the CSV-backed readers, which have no scan list to check before reading.
    """
    if "plant_age_days" not in df.columns or plant_col not in df.columns:
        if plant_age_days is not None:
            raise PlantAgeNotFoundError(
                f"Experiment {name!r} records no plant age per plant; "
                "plant_age_days cannot be applied."
            )
        return df
    if plant_age_days is not None:
        chosen = df[df["plant_age_days"] == plant_age_days]
        if chosen.empty:
            ages, _ = plant_ages(df)
            raise PlantAgeNotFoundError(
                f"No scan of experiment {name!r} is at plant age {plant_age_days} "
                f"days. Ages present: {', '.join(map(str, ages)) or 'none recorded'}."
            )
        return chosen.reset_index(drop=True)
    check_plant_ages(
        pd.DataFrame(
            {"plant_id": df[plant_col], "plant_age_days": df["plant_age_days"]}
        ).dropna(),
        name,
    )
    return df


def combine(
    batches: list[PivotedBatch],
    name: str,
    *,
    source: Optional[SourceInfo],
    recipe: Optional[RecipeFrame],
) -> ExperimentFrame:
    """Join the batches into one frame after the checks that span plants."""
    if not batches:
        return _frame(pd.DataFrame(), [], source=source, recipe=recipe, empty=True)

    scans = pd.concat([b.scans for b in batches], ignore_index=True)
    check_plant_ages(scans, name)
    check_one_scan_per_plant(scans, name)

    meta = pd.concat([b.meta for b in batches]).rename(
        columns={
            "accession_name": GENOTYPE_COL,
            "plant_qr_code": SAMPLE_ID_COL,
            "wave_number": "wave",
        }
    )
    wide = pd.concat([b.wide for b in batches])
    trait_cols = sorted(wide.columns.tolist())
    df = meta.join(wide[trait_cols]).reset_index()
    # The RPC's own order (accession, plant), so batching does not reorder rows.
    df = df.sort_values([GENOTYPE_COL, "plant_id"], kind="stable").reset_index(
        drop=True
    )
    df = df[
        [
            "plant_id",
            GENOTYPE_COL,
            SAMPLE_ID_COL,
            "wave",
            "plant_age_days",
            "date_scanned",
            "scan_id",
        ]
        + trait_cols
    ]

    dupes = df[SAMPLE_ID_COL][df[SAMPLE_ID_COL].duplicated(keep=False)]
    if not dupes.empty:
        raise AmbiguousSampleIdentityError(
            f"sample_id {dupes.iloc[0]!r} is shared by more than one plant in "
            f"experiment {name!r} (qr_code is only unique within a wave)"
        )
    return _frame(df, trait_cols, source=source, recipe=recipe)


def _frame(
    df: pd.DataFrame,
    trait_cols: list[str],
    *,
    source: Optional[SourceInfo],
    recipe: Optional[RecipeFrame],
    empty: bool = False,
) -> ExperimentFrame:
    return ExperimentFrame(
        df=df,
        trait_cols=trait_cols,
        metadata_cols=[] if empty else list(METADATA_COLS),
        genotype_col=None if empty else GENOTYPE_COL,
        replicate_col=None,
        sample_id_col=None if empty else SAMPLE_ID_COL,
        source="raw",
        resolved_source=source,
        recipe=recipe,
    )
