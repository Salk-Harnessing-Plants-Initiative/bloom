"""Recipe and plant age carried from a raw read to cleaned versions and analyses."""

from __future__ import annotations

import numpy as np
import pytest

from bloom_mcp.data_access import RecipeFrame, SupabaseReader
from bloom_mcp.data_access.recipe_notes import MIXED_AGE_WARNING, analysis_notes
from bloom_mcp.manifest import AnalysisDir
from bloom_mcp.result_store import SupabaseResultStore
from bloom_mcp.sections.core.list_experiment_recipes import list_experiment_recipes
from bloom_mcp.sections.core.load_experiment_data import load_experiment_data
from bloom_mcp.sections.sleap_roots.analysis.pca_analysis import (
    PCAAnalysisParams,
    pca_analysis,
)
from bloom_mcp.sections.sleap_roots.analysis.qc_clean import QCCleanParams, qc_clean
from bloom_mcp.tools import _ports

_EXP = "77"
_TRAITS = ("root_length", "root_angle", "root_count", "root_width")


def _seed(db, *, ages, exp=_EXP):
    """One pipeline source per scan, all recipe ``pipe-A``; plant i at ``ages[i]``."""
    rng = np.random.default_rng(0)
    off = 0 if exp == _EXP else 100_000  # distinct scan/plant/source ids
    db.seed_experiment(int(exp), "recipe exp")
    rows = []
    for i, age in enumerate(ages):
        for trait in _TRAITS:
            rows.append(
                {
                    "scan_id": off + 1000 + i,
                    "date_scanned": "2026-07-01",
                    "plant_age_days": age,
                    "wave_number": 1,
                    "plant_id": off + i,
                    "germ_day": 0,
                    "plant_qr_code": f"QR{i}",
                    "accession_name": f"acc-{i % 4}",
                    "trait_name": trait,
                    "source_id": off + 100 + i,
                    "trait_value": float(rng.normal(10 + i % 4, 1)),
                }
            )
    db.seed_traits(int(exp), rows)
    db.seed_sources(
        int(exp),
        [
            {
                "source_id": off + 100 + i,
                "source_name": f"s{i}",
                "pipeline_run_id": None,
                "recipe_key": "pipe-A",
            }
            for i in range(len(ages))
        ],
    )


@pytest.fixture
def supabase_ports(fake_supabase_storage, fake_supabase_db):
    _ports.configure(reader=SupabaseReader(), store=SupabaseResultStore())
    return fake_supabase_db


def _latest_entry(tool_class):
    return AnalysisDir("bloommcp_output", f"{_EXP}.csv", tool_class).get_version(
        "latest"
    )


def test_cleaned_version_and_pca_record_recipe_and_age(supabase_ports):
    _seed(supabase_ports, ages=[21] * 16)
    clean = qc_clean(QCCleanParams(experiment=_EXP, plant_age_days=21))
    assert "Recipe pipe-A" in clean.source_note

    entry = _latest_entry("qc")
    assert entry.recipe_key == "pipe-A"
    assert entry.plant_age_days == 21
    assert entry.n_scans == 16

    pca = pca_analysis(PCAAnalysisParams(experiment=_EXP))
    pca_entry = _latest_entry("pca")
    assert pca_entry.recipe_key == "pipe-A"
    assert pca_entry.plant_age_days == 21
    assert pca.data_notes == []


def test_pca_on_two_ages_warns(supabase_ports):
    _seed(supabase_ports, ages=[14] * 8 + [21] * 8)
    qc_clean(QCCleanParams(experiment=_EXP))
    pca = pca_analysis(PCAAnalysisParams(experiment=_EXP))
    assert any("14, 21" in n for n in pca.data_notes)
    assert _latest_entry("pca").plant_ages == [14, 21]


def test_cleaned_version_without_a_recipe_gets_the_rerun_note(supabase_ports):
    from bloom_mcp.contract import Provenance

    _seed(supabase_ports, ages=[21] * 16)
    store = SupabaseResultStore()
    frame = SupabaseReader().load_experiment(_EXP, version="raw")
    run = store.create_run(
        experiment=_EXP,
        tool_class="qc",
        provenance=Provenance.stamp(tool="qc_clean", params={}),
    )
    frame.df.to_csv(run.staging_dir / "_cleaned.csv", index=False)
    store.commit(run, {"_cleaned.csv": "_cleaned.csv"})

    pca = pca_analysis(PCAAnalysisParams(experiment=_EXP))
    assert any("before recipe-based loads" in n for n in pca.data_notes)


def test_analysis_notes_warn_only_when_asked_and_mixed():
    import pandas as pd

    from bloom_mcp.data_access import ExperimentFrame

    def frame(ages):
        return ExperimentFrame(
            df=pd.DataFrame(),
            trait_cols=[],
            metadata_cols=[],
            genotype_col=None,
            replicate_col=None,
            sample_id_col=None,
            source="v1_cleaned",
            recipe=RecipeFrame(
                recipe_key="k", recipe_kind=None, n_scans=2, plant_ages=ages
            ),
        )

    warning = MIXED_AGE_WARNING.format(ages="14, 21", then="")
    assert analysis_notes(frame((14, 21)), warn_mixed_ages=True) == [warning]
    assert analysis_notes(frame((14, 21)), warn_mixed_ages=False) == []
    assert analysis_notes(frame((21,)), warn_mixed_ages=True) == []


def test_load_summary_and_recipe_listing(supabase_ports):
    _seed(supabase_ports, ages=[14] * 4 + [21] * 4)
    summary = load_experiment_data(_EXP)
    assert "Recipe pipe-A (pipeline): 8 scans." in summary
    assert "Plant ages: 14, 21 days" in summary

    listing = list_experiment_recipes(_EXP)
    assert "recipe_key=pipe-A (pipeline): 8 scans" in listing
    assert "used when neither recipe_key nor plant_age_days is given" in listing
    assert "14 days: 4, 21 days: 4" in listing


def test_load_summary_reports_mixed_age_refusal(supabase_ports):
    _seed(supabase_ports, ages=[21] * 4)
    # Plant 0 also scanned at 14 days, under the same recipe.
    supabase_ports.seed_traits(
        int(_EXP),
        [
            {
                "scan_id": 2000,
                "date_scanned": "2026-06-24",
                "plant_age_days": 14,
                "wave_number": 1,
                "plant_id": 0,
                "germ_day": 0,
                "plant_qr_code": "QR0",
                "accession_name": "acc-0",
                "trait_name": "root_length",
                "source_id": 200,
                "trait_value": 1.0,
            }
        ],
    )
    supabase_ports.seed_sources(
        int(_EXP),
        [
            {
                "source_id": 200,
                "source_name": "s200",
                "pipeline_run_id": None,
                "recipe_key": "pipe-A",
            }
        ],
    )
    out = load_experiment_data(_EXP)
    assert "plant_age_days" in out
    assert "14 days (1 plants)" in out


def test_plot_tool_passes_the_age_through(supabase_ports):
    from bloom_mcp.sections.sleap_roots.analysis.plot_trait_histograms import (
        PlotTraitHistogramsParams,
        plot_trait_histograms,
    )

    _seed(supabase_ports, ages=[14] * 4 + [21] * 4)
    result = plot_trait_histograms(
        PlotTraitHistogramsParams(experiment=_EXP, plant_age_days=14)
    )
    assert any("Plant age: 14 days" in n for n in result.data_notes)
    assert any("4 other age" in n for n in result.data_notes)


def test_recipe_listing_without_recipes_says_so():
    from bloom_mcp.data_access import FakeReader

    _ports.configure(reader=FakeReader())
    try:
        assert "not applicable" in list_experiment_recipes("x")
    finally:
        _ports.configure(reader=SupabaseReader())


def _seed_one_source(db, *, ages):
    """One legacy bulk source (5) covering every plant; plant i at ``ages[i]``."""
    rng = np.random.default_rng(1)
    db.seed_experiment(int(_EXP), "bulk exp")
    db.seed_traits(
        int(_EXP),
        [
            {
                "scan_id": 1000 + i,
                "date_scanned": "2026-07-01",
                "plant_age_days": age,
                "wave_number": 1,
                "plant_id": i,
                "germ_day": 0,
                "plant_qr_code": f"QR{i}",
                "accession_name": f"acc-{i % 4}",
                "trait_name": trait,
                "source_id": 5,
                "trait_value": float(rng.normal(10 + i % 4, 1)),
            }
            for i, age in enumerate(ages)
            for trait in _TRAITS
        ],
    )
    db.seed_sources(
        int(_EXP), [{"source_id": 5, "source_name": "bulk", "pipeline_run_id": None}]
    )


def test_source_pinned_version_keeps_its_ages_and_is_not_called_pre_recipe(
    supabase_ports,
):
    _seed_one_source(supabase_ports, ages=[14] * 8 + [21] * 8)
    qc_clean(QCCleanParams(experiment=_EXP, source_id=5))
    assert _latest_entry("qc").plant_ages == [14, 21]

    pca = pca_analysis(PCAAnalysisParams(experiment=_EXP))
    assert not any("before recipe-based loads" in n for n in pca.data_notes)
    assert any("14, 21" in n for n in pca.data_notes)
    assert _latest_entry("pca").plant_ages == [14, 21]


def test_mixed_age_warning_carries_through_remove_outliers(supabase_ports):
    from bloom_mcp.sections.sleap_roots.analysis.remove_outliers import (
        RemoveOutliersParams,
        remove_outliers,
    )

    _seed(supabase_ports, ages=[14] * 8 + [21] * 8)
    qc_clean(QCCleanParams(experiment=_EXP))
    remove_outliers(RemoveOutliersParams(experiment=_EXP))
    assert _latest_entry("outliers").plant_ages == [14, 21]

    pca = pca_analysis(PCAAnalysisParams(experiment=_EXP))
    assert pca.source.startswith("outliers_")
    warning = next(n for n in pca.data_notes if "14, 21" in n)
    assert "remove_outliers" in warning
    assert _latest_entry("pca").plant_ages == [14, 21]


@pytest.mark.parametrize(
    "module, func, params, extra",
    [
        (
            "heritability_analysis",
            "heritability_analysis",
            "HeritabilityAnalysisParams",
            {},
        ),
        ("umap_analysis", "umap_analysis", "UMAPAnalysisParams", {}),
        ("clustering", "clustering", "ClusteringParams", {}),
    ],
)
def test_mixed_age_warning_reaches_each_analysis(
    supabase_ports, module, func, params, extra
):
    import importlib

    mod = importlib.import_module(f"bloom_mcp.sections.sleap_roots.analysis.{module}")
    _seed(supabase_ports, ages=[14] * 8 + [21] * 8)
    qc_clean(QCCleanParams(experiment=_EXP))
    result = getattr(mod, func)(getattr(mod, params)(experiment=_EXP, **extra))
    assert any("14, 21" in n for n in result.data_notes)


def test_single_age_heritability_has_no_age_warning(supabase_ports):
    from bloom_mcp.sections.sleap_roots.analysis.heritability_analysis import (
        HeritabilityAnalysisParams,
        heritability_analysis,
    )

    _seed(supabase_ports, ages=[14] * 8 + [21] * 16)
    qc_clean(QCCleanParams(experiment=_EXP, plant_age_days=21))
    result = heritability_analysis(HeritabilityAnalysisParams(experiment=_EXP))
    assert not any("plant ages" in n for n in result.data_notes)


def _commit_pre_recipe_version(tool_class):
    """A cleaned version written without recipe fields, as before this change."""
    from bloom_mcp.contract import Provenance
    from bloom_mcp.experiment_utils import CLEANED_CSV_NAME

    store = SupabaseResultStore()
    frame = SupabaseReader().load_experiment(_EXP, version="raw")
    run = store.create_run(
        experiment=_EXP,
        tool_class=tool_class,
        provenance=Provenance.stamp(tool=f"{tool_class}_run", params={}),
    )
    frame.df.to_csv(run.staging_dir / CLEANED_CSV_NAME, index=False)
    store.commit(run, {CLEANED_CSV_NAME: CLEANED_CSV_NAME})


def test_load_summary_shows_the_rerun_note(supabase_ports):
    _seed(supabase_ports, ages=[21] * 16)
    _commit_pre_recipe_version("qc")
    summary = load_experiment_data(_EXP)
    assert "v1_cleaned" in summary
    assert "before recipe-based loads" in summary


def test_rerun_note_on_an_outliers_version_names_remove_outliers(supabase_ports):
    _seed(supabase_ports, ages=[21] * 16)
    _commit_pre_recipe_version("qc")
    _commit_pre_recipe_version("outliers")
    pca = pca_analysis(PCAAnalysisParams(experiment=_EXP))
    assert pca.source.startswith("outliers_")
    note = next(n for n in pca.data_notes if "before recipe-based loads" in n)
    assert "remove_outliers" in note


def test_rerun_note_on_a_qc_version_does_not_name_remove_outliers(supabase_ports):
    _seed(supabase_ports, ages=[21] * 16)
    _commit_pre_recipe_version("qc")
    pca = pca_analysis(PCAAnalysisParams(experiment=_EXP))
    note = next(n for n in pca.data_notes if "before recipe-based loads" in n)
    assert "remove_outliers" not in note


def test_summarize_trait_takes_an_age(supabase_ports):
    from bloom_mcp.sections.phenotyping_segmentation.summarize_trait import (
        SummarizeTraitParams,
        summarize_trait,
    )

    _seed(supabase_ports, ages=[14] * 8 + [21] * 8)
    result = summarize_trait(
        SummarizeTraitParams(experiment=_EXP, trait="root_length", plant_age_days=21)
    )
    assert sum(r.n for r in result.by_accession) == 8
    assert any("Plant age: 21 days" in n for n in result.data_notes)


def test_cross_experiment_correlations_reports_each_inputs_notes(supabase_ports):
    from bloom_mcp.sections.sleap_roots.analysis.cross_experiment_correlations import (
        CrossExperimentCorrelationsParams,
        cross_experiment_correlations,
    )

    _seed(supabase_ports, ages=[14] * 8 + [21] * 8)
    _seed(supabase_ports, ages=[21] * 16, exp="78")
    qc_clean(QCCleanParams(experiment=_EXP))
    qc_clean(QCCleanParams(experiment="78"))
    result = cross_experiment_correlations(
        CrossExperimentCorrelationsParams(experiment_1=_EXP, experiment_2="78")
    )
    assert any(n.startswith(f"{_EXP}: ") and "14, 21" in n for n in result.data_notes)
    assert not any(n.startswith("78: ") for n in result.data_notes)


def _row(scan_id, plant_id, age, source_id):
    return {
        "scan_id": scan_id,
        "date_scanned": "2026-07-01",
        "plant_age_days": age,
        "wave_number": 1,
        "plant_id": plant_id,
        "germ_day": 0,
        "plant_qr_code": f"QR{plant_id}",
        "accession_name": "acc-0",
        "trait_name": "root_length",
        "source_id": source_id,
        "trait_value": 1.0,
    }


def test_recipe_listing_marks_only_the_larger_recipe(supabase_ports):
    db = supabase_ports
    db.seed_experiment(int(_EXP), "two recipes")
    # legacy:5 covers 4 plants (2 at 14, 2 at 21); pipe-B covers 2 plants at 21.
    db.seed_traits(
        int(_EXP), [_row(1000 + i, i, 14 if i < 2 else 21, 5) for i in range(4)]
    )
    db.seed_traits(int(_EXP), [_row(2000 + i, 10 + i, 21, 300 + i) for i in range(2)])
    db.seed_sources(
        int(_EXP),
        [{"source_id": 5, "source_name": "bulk", "pipeline_run_id": None}]
        + [
            {
                "source_id": 300 + i,
                "source_name": "p",
                "pipeline_run_id": None,
                "recipe_key": "pipe-B",
            }
            for i in range(2)
        ],
    )
    lines = list_experiment_recipes(_EXP).splitlines()
    legacy = next(i for i, ln in enumerate(lines) if "recipe_key=legacy:5" in ln)
    pipe = next(i for i, ln in enumerate(lines) if "recipe_key=pipe-B" in ln)
    assert "used when neither recipe_key nor plant_age_days" in lines[legacy]
    assert "used when neither" not in lines[pipe]
    assert "14 days: 2, 21 days: 2" in lines[legacy + 1]
    assert "21 days: 2" in lines[pipe + 1]


def test_load_summary_states_what_was_left_out_and_why(supabase_ports):
    db = supabase_ports
    db.seed_experiment(int(_EXP), "left out")
    db.seed_traits(
        int(_EXP),
        [_row(1000 + i, i, 21, 100 + i) for i in range(4)]  # pipe-A, 4 scans
        + [_row(2000, 20, 21, 200)]  # pipe-B, other recipe
        + [_row(3000, 30, 21, None)],  # source-less only: legacy only
    )
    db.seed_scans(
        int(_EXP),
        [{"scan_id": 4000, "plant_id": 40, "qr_code": "QR40", "plant_age_days": 21}],
    )  # no traits
    db.seed_sources(
        int(_EXP),
        [
            {
                "source_id": 100 + i,
                "source_name": "p",
                "pipeline_run_id": None,
                "recipe_key": "pipe-A",
            }
            for i in range(4)
        ]
        + [
            {
                "source_id": 200,
                "source_name": "p",
                "pipeline_run_id": None,
                "recipe_key": "pipe-B",
            }
        ],
    )
    summary = load_experiment_data(_EXP)
    assert "Recipe pipe-A (pipeline): 4 scans." in summary
    assert "Left out: 1 other recipe, 1 legacy only, 1 no traits." in summary
    assert "Other recipes: pipe-B (1 scans), unattributed (1 scans)." in summary


@pytest.mark.parametrize(
    "key, ok",
    [
        ("a" * 64, True),
        ("legacy:5", True),
        ("unattributed", True),
        ("A" * 64, False),
        ("legacy:x", False),
        ("x" * 500, False),
        ("pipe-A; drop", False),
    ],
)
def test_recipe_key_format_is_checked_at_input(key, ok):
    from pydantic import ValidationError

    if ok:
        QCCleanParams(experiment=_EXP, recipe_key=key)
    else:
        with pytest.raises(ValidationError):
            QCCleanParams(experiment=_EXP, recipe_key=key)


def test_negative_plant_age_is_refused_at_input():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        QCCleanParams(experiment=_EXP, plant_age_days=-1)


def test_recipe_listing_says_not_found_for_a_missing_experiment(supabase_ports):
    out = list_experiment_recipes("999999")
    assert "could not be resolved" in out
    assert "no trait data" not in out


def test_recipe_listing_says_no_trait_data_for_an_empty_experiment(supabase_ports):
    supabase_ports.seed_experiment(int(_EXP), "empty")
    assert "has no trait data on record" in list_experiment_recipes(_EXP)
