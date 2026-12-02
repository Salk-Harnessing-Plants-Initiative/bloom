"""Raw reads by recipe and plant age, in scan batches (bloom#936, bloom#1213)."""

from __future__ import annotations

import pandas as pd
import pytest

import bloom_mcp.data_access.supabase_reader as _reader_mod
from bloom_mcp.data_access import (
    AmbiguousSourceSelectionError,
    ExperimentReadError,
    FakeReader,
    LocalReader,
    MixedPlantAgeError,
    MultipleScansPerPlantError,
    PlantAgeNotFoundError,
    RecipeNotFoundError,
    SourcePinningUnsupportedError,
    SupabaseReader,
)

_EXP = 77


def _row(scan_id, plant_id, *, source_id, age=21, trait="root_length", value=1.0):
    return {
        "scan_id": scan_id,
        "date_scanned": "2026-07-01",
        "plant_age_days": age,
        "wave_number": 1,
        "plant_id": plant_id,
        "germ_day": 0,
        "plant_qr_code": f"QR{plant_id}",
        "accession_name": f"acc-{plant_id % 3}",
        "trait_name": trait,
        "source_id": source_id,
        "trait_value": value,
    }


def _seed(db, scans, *, recipes):
    """``scans``: (scan_id, plant_id, source_id, age). ``recipes``: source_id -> key."""
    db.seed_experiment(_EXP, "recipe exp")
    rows = []
    for scan_id, plant_id, source_id, age in scans:
        for trait in ("root_length", "root_angle"):
            rows.append(
                _row(
                    scan_id,
                    plant_id,
                    source_id=source_id,
                    age=age,
                    trait=trait,
                    value=float(scan_id),
                )
            )
    db.seed_traits(_EXP, rows)
    db.seed_sources(
        _EXP,
        [
            {
                "source_id": sid,
                "source_name": f"s{sid}",
                "pipeline_run_id": None,
                "recipe_key": key,
            }
            for sid, key in recipes.items()
        ],
    )


def _pipeline(db, n=12, *, key="pipe-A", first_source=100, age=21):
    """One source per scan, all one recipe — the pipeline's shape."""
    scans = [(1000 + i, i, first_source + i, age) for i in range(n)]
    _seed(db, scans, recipes={first_source + i: key for i in range(n)})


def _load(**kwargs):
    return SupabaseReader().load_experiment(str(_EXP), **kwargs)


# --- one recipe per frame ----------------------------------------------------


def test_pipeline_experiment_loads_every_scan(fake_supabase_storage, fake_supabase_db):
    _pipeline(fake_supabase_db, 12)
    frame = _load()
    assert len(frame.df) == 12
    assert frame.recipe.recipe_key == "pipe-A"
    assert frame.recipe.n_scans == 12
    assert frame.resolved_source is None


def test_larger_recipe_wins_over_newer(fake_supabase_storage, fake_supabase_db):
    scans = [(1000 + i, i, 5, 21) for i in range(12)]  # legacy bulk source 5
    scans += [(2000 + i, 50 + i, 900 + i, 21) for i in range(3)]  # newer pipeline
    _seed(
        fake_supabase_db,
        scans,
        recipes={5: None, **{900 + i: "pipe-new" for i in range(3)}},
    )
    frame = _load()
    assert frame.recipe.recipe_key == "legacy:5"
    assert len(frame.df) == 12
    assert frame.recipe.other_recipes == (("pipe-new", 3),)
    assert dict(frame.recipe.excluded)["other_recipe"] == 3


def test_recipe_pin_loads_that_recipe(fake_supabase_storage, fake_supabase_db):
    scans = [(1000 + i, i, 5, 21) for i in range(12)]
    scans += [(2000 + i, 50 + i, 900 + i, 21) for i in range(3)]
    _seed(
        fake_supabase_db,
        scans,
        recipes={5: None, **{900 + i: "pipe-new" for i in range(3)}},
    )
    frame = _load(recipe_key="pipe-new")
    assert len(frame.df) == 3
    assert set(frame.df["scan_id"]) == {2000, 2001, 2002}


def test_unknown_recipe_is_refused(fake_supabase_storage, fake_supabase_db):
    _pipeline(fake_supabase_db, 2)
    with pytest.raises(RecipeNotFoundError, match="pipe-A"):
        _load(recipe_key="nope")


def test_recipe_and_source_pins_together_are_refused(
    fake_supabase_storage, fake_supabase_db
):
    _pipeline(fake_supabase_db, 2)
    with pytest.raises(AmbiguousSourceSelectionError):
        _load(recipe_key="pipe-A", source_id=100)
    assert "get_experiment_traits" not in fake_supabase_db.rpc_calls


def test_source_pin_reads_that_source(fake_supabase_storage, fake_supabase_db):
    _pipeline(fake_supabase_db, 3)
    frame = _load(source_id=101)
    assert len(frame.df) == 1
    assert frame.resolved_source.source_id == 101
    assert frame.recipe.recipe_key is None


# --- plant ages ----------------------------------------------------------------


def _two_ages(db):
    """Plants 0-3 scanned at 14 and 21 days; plants 4-5 at 21 only."""
    scans = [(1000 + i, i, 100 + i, 14) for i in range(4)]
    scans += [(2000 + i, i, 200 + i, 21) for i in range(6)]
    _seed(
        db,
        scans,
        recipes={
            **{100 + i: "pipe-A" for i in range(4)},
            **{200 + i: "pipe-A" for i in range(6)},
        },
    )


def test_age_pin_loads_that_age_only(fake_supabase_storage, fake_supabase_db):
    _two_ages(fake_supabase_db)
    frame = _load(plant_age_days=21)
    assert len(frame.df) == 6
    assert set(frame.df["plant_age_days"]) == {21}
    assert frame.recipe.plant_age_days == 21
    assert dict(frame.recipe.excluded)["other_age"] == 4


def test_repeated_plants_at_two_ages_refused_before_reading_traits(
    fake_supabase_storage, fake_supabase_db
):
    _two_ages(fake_supabase_db)
    with pytest.raises(MixedPlantAgeError) as exc:
        _load()
    assert "14 days (4 plants)" in str(exc.value)
    assert "21 days (6 plants)" in str(exc.value)
    assert "plant_age_days" in str(exc.value)
    assert isinstance(exc.value, MultipleScansPerPlantError)
    assert "get_experiment_traits" not in fake_supabase_db.rpc_calls


def test_different_ages_on_different_plants_load(
    fake_supabase_storage, fake_supabase_db
):
    scans = [(1000 + i, i, 100 + i, 14 if i < 3 else 21) for i in range(6)]
    _seed(fake_supabase_db, scans, recipes={100 + i: "pipe-A" for i in range(6)})
    frame = _load()
    assert len(frame.df) == 6
    assert frame.recipe.plant_ages == (14, 21)
    assert frame.recipe.plant_age_days is None


def test_absent_age_is_refused_listing_ages(fake_supabase_storage, fake_supabase_db):
    _two_ages(fake_supabase_db)
    with pytest.raises(PlantAgeNotFoundError, match="14, 21"):
        _load(plant_age_days=30)


def test_scans_with_no_age_are_left_out_by_an_age_pin(
    fake_supabase_storage, fake_supabase_db
):
    scans = [(1000 + i, i, 100 + i, 21) for i in range(3)]
    scans += [(2000, 9, 300, None)]
    _seed(fake_supabase_db, scans, recipes={100: "p", 101: "p", 102: "p", 300: "p"})
    frame = _load(plant_age_days=21)
    assert len(frame.df) == 3
    assert dict(frame.recipe.excluded)["other_age"] == 1


def test_same_age_rescan_still_refused(fake_supabase_storage, fake_supabase_db):
    scans = [(1000, 1, 100, 21), (1001, 1, 101, 21), (1002, 2, 102, 21)]
    _seed(fake_supabase_db, scans, recipes={100: "p", 101: "p", 102: "p"})
    with pytest.raises(MultipleScansPerPlantError) as exc:
        _load()
    assert not isinstance(exc.value, MixedPlantAgeError)


# --- batches -------------------------------------------------------------------


def test_batching_does_not_change_the_frame(
    fake_supabase_storage, fake_supabase_db, monkeypatch
):
    _pipeline(fake_supabase_db, 7)
    whole = _load()
    monkeypatch.setattr(_reader_mod, "TRAIT_READ_SCAN_BATCH", 2)
    before = fake_supabase_db.rpc_calls.count("get_experiment_traits")
    batched = _load()
    assert fake_supabase_db.rpc_calls.count("get_experiment_traits") - before == 4
    pd.testing.assert_frame_equal(whole.df, batched.df)


def test_plant_split_across_batches_is_still_caught(
    fake_supabase_storage, fake_supabase_db, monkeypatch
):
    # Plant 1 has two scans at one age, in different batches of 1 (source pin path,
    # so the pre-read scan check does not see it).
    scans = [(1000, 1, 5, 21), (1001, 2, 5, 21), (1002, 1, 5, 21)]
    _seed(fake_supabase_db, scans, recipes={5: None})
    monkeypatch.setattr(_reader_mod, "TRAIT_READ_SCAN_BATCH", 1)
    with pytest.raises(MultipleScansPerPlantError):
        _load(source_id=5)


def test_a_failed_batch_fails_the_read(
    fake_supabase_storage, fake_supabase_db, monkeypatch
):
    _pipeline(fake_supabase_db, 4)
    monkeypatch.setattr(_reader_mod, "TRAIT_READ_SCAN_BATCH", 2)
    real = fake_supabase_db.call_rpc
    calls = {"n": 0}

    def flaky(fn, params):
        if fn == "get_experiment_traits":
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("statement timeout")
        return real(fn, params)

    import bloom_mcp.supabase_client as _sc

    monkeypatch.setattr(_sc, "call_rpc", flaky)
    with pytest.raises(ExperimentReadError):
        _load()


# --- readers without recipes ----------------------------------------------------


def _wide(ages):
    return pd.DataFrame(
        {
            "plant_id": list(range(len(ages))),
            "Genotype": ["g1", "g2"] * (len(ages) // 2),
            "plant_age_days": ages,
            "root_length": [1.0] * len(ages),
        }
    )


@pytest.mark.parametrize("make", [FakeReader])
def test_fake_reader_refuses_a_recipe_pin(make):
    reader = make()
    reader.add_experiment("e", _wide([21, 21]))
    with pytest.raises(SourcePinningUnsupportedError):
        reader.load_experiment("e", recipe_key="x")


def test_fake_reader_applies_an_age_pin():
    reader = FakeReader()
    reader.add_experiment("e", _wide([14, 21, 14, 21]))
    frame = reader.load_experiment("e", plant_age_days=14)
    assert list(frame.df["plant_age_days"]) == [14, 14]


@pytest.fixture
def local_root(tmp_path, monkeypatch):
    inp = tmp_path / "in"
    inp.mkdir()
    monkeypatch.setenv("BLOOM_STORAGE_BACKEND", "local")
    monkeypatch.setenv("BLOOM_STORAGE_LOCAL_ROOT", str(tmp_path / "store"))
    monkeypatch.setenv("BLOOM_EXPERIMENT_LOCAL_ROOT", str(inp))
    monkeypatch.setenv("BLOOM_STORAGE_URL", "http://localhost/output")
    return inp


def test_local_reader_refuses_a_recipe_pin(local_root):
    _wide([21, 21]).to_csv(local_root / "e.csv", index=False)
    with pytest.raises(SourcePinningUnsupportedError):
        LocalReader().load_experiment("e.csv", recipe_key="x")


def test_local_reader_applies_an_age_pin_and_refuses_mixed_ages(local_root):
    _wide([14, 21, 14, 21]).to_csv(local_root / "e.csv", index=False)
    frame = LocalReader().load_experiment("e.csv", version="raw", plant_age_days=21)
    assert list(frame.df["plant_age_days"]) == [21, 21]
    mixed = _wide([14, 21])
    mixed["plant_id"] = [1, 1]
    mixed.to_csv(local_root / "m.csv", index=False)
    with pytest.raises(MixedPlantAgeError):
        LocalReader().load_experiment("m.csv", version="raw")


def test_source_pin_with_an_age_it_does_not_cover_is_refused(
    fake_supabase_storage, fake_supabase_db
):
    # Source 100 covers one scan at 14 days; the experiment also has 21-day scans.
    _two_ages(fake_supabase_db)
    with pytest.raises(PlantAgeNotFoundError) as exc:
        _load(source_id=100, plant_age_days=21)
    assert "source 100" in str(exc.value)
    assert "21 days" in str(exc.value)


def test_qc_clean_reports_the_age_not_a_column_error(
    fake_supabase_storage, fake_supabase_db
):
    from bloom_mcp.contract import BloomMCPError
    from bloom_mcp.sections.sleap_roots.analysis.qc_clean import (
        QCCleanParams,
        qc_clean,
    )
    from bloom_mcp.tools import _ports

    _two_ages(fake_supabase_db)
    _ports.configure(reader=SupabaseReader())
    with pytest.raises(BloomMCPError) as exc:
        qc_clean(QCCleanParams(experiment=str(_EXP), source_id=100, plant_age_days=21))
    assert "plant age 21" in exc.value.message


@pytest.mark.parametrize("version", ["latest", "v1"])
def test_fake_reader_refuses_an_age_on_a_cleaned_version(version):
    reader = FakeReader()
    reader.add_experiment("e", _wide([14, 21, 14, 21]))
    reader.add_cleaned_version("e", "v1", _wide([14, 21, 14, 21]))
    with pytest.raises(AmbiguousSourceSelectionError):
        reader.load_experiment("e", version=version, plant_age_days=21)
    frame = reader.load_experiment("e", version="raw", plant_age_days=21)
    assert list(frame.df["plant_age_days"]) == [21, 21]


def test_default_recipe_is_chosen_within_the_pinned_age(
    fake_supabase_storage, fake_supabase_db
):
    # Recipe A: 6 plants at 14 days + 1 at 21. Recipe B: 3 plants at 21 days.
    scans = [(1000 + i, i, 100 + i, 14) for i in range(6)] + [(1006, 6, 106, 21)]
    scans += [(2000 + i, 20 + i, 200 + i, 21) for i in range(3)]
    _seed(
        fake_supabase_db,
        scans,
        recipes={
            **{100 + i: "A" for i in range(7)},
            **{200 + i: "B" for i in range(3)},
        },
    )
    assert _load().recipe.recipe_key == "A"
    at_21 = _load(plant_age_days=21)
    assert at_21.recipe.recipe_key == "B"
    assert len(at_21.df) == 3


def test_a_read_past_its_time_budget_says_how_to_narrow_it(
    fake_supabase_storage, fake_supabase_db, monkeypatch
):
    from bloom_mcp.data_access import ExperimentTooLargeError

    _pipeline(fake_supabase_db, 4)
    monkeypatch.setattr(_reader_mod, "TRAIT_READ_SCAN_BATCH", 1)
    monkeypatch.setattr(_reader_mod, "TRAIT_READ_BUDGET_S", -1.0)
    with pytest.raises(ExperimentTooLargeError) as exc:
        _load()
    assert "4 scans; 1 read" in str(exc.value)
    assert "plant_age_days" in str(exc.value)
    assert fake_supabase_db.rpc_calls.count("get_experiment_traits") == 1


@pytest.mark.parametrize(
    "kwargs", [{}, {"recipe_key": "pipe-A"}, {"plant_age_days": 21}, {"source_id": 5}]
)
def test_a_missing_experiment_is_not_found_whatever_the_pin(
    fake_supabase_storage, fake_supabase_db, kwargs
):
    from bloom_mcp.data_access import ExperimentNotFoundError

    with pytest.raises(ExperimentNotFoundError):
        SupabaseReader().load_experiment("999999", **kwargs)


def test_an_empty_experiment_still_loads_empty(fake_supabase_storage, fake_supabase_db):
    fake_supabase_db.seed_experiment(_EXP, "empty")
    frame = _load()
    assert frame.df.empty and frame.recipe is None
