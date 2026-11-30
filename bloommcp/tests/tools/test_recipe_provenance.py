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


def _seed(db, *, ages):
    """One pipeline source per scan, all recipe ``pipe-A``; plant i at ``ages[i]``."""
    rng = np.random.default_rng(0)
    db.seed_experiment(int(_EXP), "recipe exp")
    rows = []
    for i, age in enumerate(ages):
        for trait in _TRAITS:
            rows.append(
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
                    "source_id": 100 + i,
                    "trait_value": float(rng.normal(10 + i % 4, 1)),
                }
            )
    db.seed_traits(int(_EXP), rows)
    db.seed_sources(
        int(_EXP),
        [
            {
                "source_id": 100 + i,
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

    warning = MIXED_AGE_WARNING.format(ages="14, 21")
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
    assert "used when no recipe_key is given" in listing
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
