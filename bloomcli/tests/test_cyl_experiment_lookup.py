"""Shared experiment-name lookup (`cyl/_experiment.py`), used by `cyl download` and `cyl waves list`."""

import click
import pytest

from bloomctl.cyl._experiment import resolve_experiment_id


def _row(id, name, species="Soybean"):
    return {
        "id": id,
        "name": name,
        "species_name": species,
        "created_at": "2026-01-15T00:00",
    }


def _search(rows, seen=None):
    def search(client, query, species=None):
        if seen is not None:
            seen.append((query, species))
        return rows

    return search


def test_one_match_returns_its_id_and_says_so(capsys):
    seen = []
    got = resolve_experiment_id(
        object(),
        "drought",
        "Arabidopsis",
        search=_search([_row(2, "Drought", "Arabidopsis")], seen),
    )
    assert got == 2
    assert seen == [("drought", "Arabidopsis")]
    assert "Matched: Drought (Arabidopsis) (id 2)" in capsys.readouterr().err


def test_no_match_names_the_query_and_species():
    with pytest.raises(click.ClickException) as exc:
        resolve_experiment_id(object(), "nope", "Rice", search=_search([]))
    assert exc.value.message == "No experiment matches 'nope' for species 'Rice'."


def test_no_match_without_species():
    with pytest.raises(click.ClickException) as exc:
        resolve_experiment_id(object(), "nope", None, search=_search([]))
    assert exc.value.message == "No experiment matches 'nope'."


def test_several_matches_list_candidates_and_suggest_narrowing():
    with pytest.raises(click.ClickException) as exc:
        resolve_experiment_id(
            object(), "soy", None, search=_search([_row(6, "soy A"), _row(18, "soy B")])
        )
    msg = exc.value.message
    assert msg.startswith(
        "2 experiments match 'soy' — narrow it (--species) or pass --experiment-id:"
    )
    assert "  6  soy A (Soybean)  2026-01-15" in msg
    assert "  18  soy B (Soybean)  2026-01-15" in msg


def test_search_errors_become_clean_messages():
    from postgrest import APIError

    def boom(client, query, species=None):
        raise APIError(
            {"message": "search query too long (max 200 characters)", "code": "P0001"}
        )

    with pytest.raises(click.ClickException) as exc:
        resolve_experiment_id(object(), "x" * 201, None, search=boom)
    assert "search query too long" in exc.value.message
