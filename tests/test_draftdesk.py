"""Test suite for the DraftDesk pipeline (pytest).

Run with:  python -m pytest -q
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from draftdesk import brief, dataset, fearless, model, simulate, tendencies
from draftdesk.dataset import Dataset, DatasetError

DATA = Path(__file__).resolve().parents[1] / "data" / "sample-scouting.json"


@pytest.fixture(scope="module")
def data() -> Dataset:
    return dataset.load(DATA)


@pytest.fixture(scope="module")
def fitted(data: Dataset) -> model.Model:
    return model.train(data)[0]


# ---------------------------------------------------------------- dataset ---
def test_dataset_loads(data: Dataset):
    assert len(data.games) >= 100
    assert len(data.champions) == 120
    assert {"TOP", "JUNGLE", "MID", "BOT", "SUPPORT"} == set(dataset.ROLES)


def test_every_game_has_ten_picks(data: Dataset):
    for game in data.games:
        assert len(game["picks"]) == 10, game["id"]
        assert {p["role"] for p in game["picks"]} == set(dataset.ROLES)


def test_winner_is_in_game(data: Dataset):
    for game in data.games:
        assert game["winner"] in (game["blue"], game["red"])


def test_unknown_champion_raises():
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    raw["games"][0]["picks"][0]["champion"] = "not-a-champion"
    with pytest.raises(DatasetError):
        dataset.parse(raw)


def test_missing_key_raises():
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    del raw["comfort"]
    with pytest.raises(DatasetError):
        dataset.parse(raw)


def test_team_ids_unique(data: Dataset):
    ids = dataset.team_ids(data)
    assert len(ids) == len(set(ids)) == 6


# ---------------------------------------------------------------- fearless ---
def test_used_in_game_hard_includes_bans(data: Dataset):
    game = data.games[0]
    used = fearless.used_in_game(game, "hard")
    assert {b["champion"] for b in game["bans"]} <= used


def test_used_in_game_soft_excludes_bans(data: Dataset):
    game = data.games[0]
    used = fearless.used_in_game(game, "soft")
    assert used == {p["champion"] for p in game["picks"]}


def test_sample_series_respect_hard_fearless(data: Dataset):
    for series in fearless.series_groups(data).values():
        assert fearless.validate_series(series, "hard") == []


def test_validate_series_catches_reuse(data: Dataset):
    series = fearless.series_groups(data)["ashfall-s1"]
    broken = json.loads(json.dumps(series))
    broken[1]["picks"][0]["champion"] = broken[0]["picks"][0]["champion"]
    broken[1]["picks"][0]["role"] = broken[0]["picks"][0]["role"]
    assert fearless.validate_series(broken, "hard")


def test_pool_shrinks_across_series(data: Dataset):
    series = fearless.series_groups(data)["ashfall-s3"]
    timeline = fearless.pool_timeline(data, series, "hard")
    sizes = [row["pool"] for row in timeline]
    assert sizes == sorted(sizes, reverse=True)
    assert timeline[0]["pool"] == len(data.champions)


def test_pool_timeline_game_one_has_no_locks(data: Dataset):
    series = fearless.series_groups(data)["vanguard-s1"]
    timeline = fearless.pool_timeline(data, series, "hard")
    assert timeline[0]["locked"] == 0
    assert timeline[0]["newlyLocked"]


def test_legal_pool_excludes_locked(data: Dataset):
    series = fearless.series_groups(data)["vanguard-s1"]
    locked = fearless.locked_before(data, series, 2, "hard")
    pool = fearless.legal_pool(data, series, 2, "hard")
    assert locked and not (locked & set(pool))


def test_role_pool_after_counts(data: Dataset):
    locked = set(list(data.champions)[:20])
    counts = fearless.role_pool_after(data, locked)
    assert sum(counts.values()) == len(data.champions) - 20


def test_bad_mode_rejected(data: Dataset):
    series = fearless.series_groups(data)["vanguard-s1"]
    with pytest.raises(DatasetError):
        fearless.locked_before(data, series, 2, "nonsense")


# -------------------------------------------------------------- tendencies ---
def test_team_summary_counts(data: Dataset):
    summary = tendencies.team_summary(data, "ashfall")
    assert summary["games"] == len(data.games_of("ashfall"))
    assert summary["series"] >= 8
    assert 0 <= summary["winRate"] <= 100


def test_champion_table_rates(data: Dataset):
    table = tendencies.champion_table(data, "vanguard")
    assert table
    top = table[0]
    assert 0 <= top["pickRate"] <= 100
    assert set(top["byGameIndex"]) == {"G1", "G2", "G3+"}
    assert sum(r["picks"] for r in table) == 5 * len(data.games_of("vanguard"))


def test_champion_table_role_filter(data: Dataset):
    table = tendencies.champion_table(data, "vanguard", role="MID")
    assert all(row["role"] == "MID" for row in table)


def test_first_rotation_is_three(data: Dataset):
    rotation = tendencies.first_rotation(data, "ironclad")
    assert rotation
    total = sum(r["count"] for r in rotation)
    assert total <= 3 * len(data.games_of("ironclad"))


def test_pool_pressure_buckets(data: Dataset):
    pressure = tendencies.pool_pressure(data, "zenith")
    assert "G1" in pressure and "G3+" in pressure
    for bucket in pressure.values():
        assert 0 <= bucket["winRate"] <= 100
        assert 0 < bucket["avgComfort"] <= 1


def test_ban_response_has_evidence(data: Dataset):
    response = tendencies.ban_response(data, "riptide")
    assert response["games"] == len(data.games_of("riptide"))
    for row in response["bans"]:
        assert row["gamesBanned"] >= 1
        assert row["confidence"] in {"low", "medium", "high"}


def test_confidence_thresholds():
    assert tendencies.confidence(3) == "low"
    assert tendencies.confidence(10) == "medium"
    assert tendencies.confidence(25) == "high"


# ---------------------------------------------------------------- simulate ---
def test_tendency_scores_respect_locks(data: Dataset):
    jungle = [cid for cid, champ in data.champions.items() if champ["role"] == "JUNGLE"]
    locked = set(jungle[:5])
    scores = simulate.tendency_scores(data, "ashfall", "JUNGLE", locked, 1)
    assert scores and not (set(scores) & locked)


def test_likely_draft_fills_every_role(data: Dataset):
    draft = simulate.likely_draft(data, "vanguard", 1, set())
    assert len(draft) == 5
    assert {p["role"] for p in draft} == set(dataset.ROLES)
    assert len({p["champion"] for p in draft}) == 5


def test_likely_draft_honours_exclusion(data: Dataset):
    draft = simulate.likely_draft(data, "vanguard", 1, set(), excluded="fizz")
    assert all(p["champion"] != "fizz" for p in draft)


def test_win_probability_bounds(data: Dataset, fitted):
    p = simulate.win_probability(data, fitted, "c9", "ashfall", True, set(), 1)
    assert 0.0 < p < 1.0


def test_ban_impact_has_evidence(data: Dataset, fitted):
    impact = simulate.ban_impact(data, fitted, "c9", "vanguard", "fizz", 1)
    assert impact["evidence"]["gamesAnalyzed"] == len(data.games_of("vanguard"))
    assert impact["evidence"]["picks"] >= 1
    assert -100 <= impact["deltaPct"] <= 100


def test_series_ban_value_per_game(data: Dataset, fitted):
    value = simulate.series_ban_value(data, fitted, "c9", "vanguard", "fizz", games_in_series=3)
    assert len(value["perGame"]) == 3
    assert value["gamesInSeries"] == 3


def test_rank_bans_sorted(data: Dataset, fitted):
    ranks = simulate.rank_bans(data, fitted, "c9", "ashfall", 1)
    deltas = [r["series"]["seriesDeltaPct"] for r in ranks]
    assert deltas == sorted(deltas, reverse=True)
    assert len({r["champion"] for r in ranks}) == len(ranks)


# ------------------------------------------------------------------- model ---
def test_fit_learns_separable_data():
    rows = []
    for i in range(60):
        strength = i / 10 - 3
        rows.append(({"strength": strength, "synergy": 0.0, "counter": 0.0, "diversity": 0.0, "side": 0.0},
                     1 if strength > 0 else 0))
    fitted = model.fit(rows, epochs=1500)
    assert fitted.weights["strength"] > 0
    assert fitted.probability({"strength": 3, "synergy": 0, "counter": 0, "diversity": 0, "side": 0}) > 0.8
    assert fitted.probability({"strength": -3, "synergy": 0, "counter": 0, "diversity": 0, "side": 0}) < 0.2


def test_probability_monotonic(fitted):
    base = {"strength": 0.0, "synergy": 0.0, "counter": 0.0, "diversity": 0.0, "side": 0.0}
    low = fitted.probability(base)
    high = fitted.probability({**base, "strength": 0.5})
    assert high > low


def test_training_metrics_present(data: Dataset):
    _, metrics = model.train(data)
    assert metrics["holdout"]["games"] > 0
    assert 0 <= metrics["holdout"]["brier"] <= 0.25
    assert metrics["holdout"]["accuracy"] > 0.6
    assert metrics["split"]["trainSeries"] > metrics["split"]["holdoutSeries"]


def test_model_roundtrip(tmp_path):
    m = model.Model(intercept=0.1, weights={"strength": 1.0, "synergy": 0.0, "counter": 0.0,
                                            "diversity": 0.0, "side": 0.2}, metrics={})
    path = tmp_path / "model.json"
    model.save(m, path)
    loaded = model.load(path)
    assert loaded.intercept == pytest.approx(0.1)
    assert loaded.probability({"strength": 0, "synergy": 0, "counter": 0, "diversity": 0, "side": 0}) == \
        pytest.approx(1 / (1 + math.exp(-0.1)))


def test_features_are_symmetric(data: Dataset):
    game = data.games[0]
    blue = data.picks_of(game, game["blue"])
    red = data.picks_of(game, game["red"])
    forward = model.features_for(data, blue, red, game["blue"], game["red"])
    backward = model.features_for(data, red, blue, game["red"], game["blue"])
    for key in ("strength", "synergy", "counter", "diversity"):
        assert forward[key] == pytest.approx(-backward[key], abs=1e-9)


# ------------------------------------------------------------------- brief ---
def test_brief_sections(data: Dataset):
    text = brief.render(data, "vanguard")
    for heading in ("# Pre-match brief", "## 1. What they open with", "## 2. Their pool",
                    "## 3. Bans that actually cost them", "## 4. Macro signature", "## 5. Draft plan"):
        assert heading in text


def test_brief_mentions_primary_ban(data: Dataset, fitted):
    ranks = simulate.rank_bans(data, fitted, "c9", "ashfall", 1)
    text = brief.render(data, "ashfall", ranks)
    assert ranks[0]["name"] in text


# --------------------------------------------------------------------- cli ---
def test_cli_build_writes_artifacts(tmp_path):
    from draftdesk.cli import main

    out = tmp_path / "web" / "data"
    main(["build", "--data", str(DATA), "--out", str(out)])
    for name in ("analysis.json", "model.json", "dataset.json"):
        assert (out / name).exists()
    analysis = json.loads((out / "analysis.json").read_text(encoding="utf-8"))
    assert analysis["ourTeam"] == "c9"
    assert len(analysis["opponents"]) == 5
    assert (out / "briefs" / "ashfall.md").exists()
