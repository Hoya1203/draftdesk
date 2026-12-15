"""Ban-impact analysis — the counterfactual behind a ban recommendation.

A coach's question is "if this champion comes off their board, how much worse is
their draft?" DraftDesk answers it by rebuilding *their most likely draft* (the
champion they actually reach for at each role, weighted by how often they pick it
in this fearless position and how comfortable the player is on it) both with and
without the champion, then scoring both drafts with the trained win-probability
model. Every number travels with the raw evidence it came from: how many games,
how many times they picked or got banned.
"""
from __future__ import annotations

from collections import Counter

from .dataset import Dataset
from .model import Model, features_for

ROLES = ("TOP", "JUNGLE", "MID", "BOT", "SUPPORT")

# How much a pick is driven by habit vs raw champion strength.
TENDENCY_WEIGHTS = {"frequency": 3.0, "comfort": 3.0, "power": 0.8}


def _bucket(game_index: int) -> str:
    if game_index <= 1:
        return "G1"
    if game_index == 2:
        return "G2"
    return "G3+"


def role_frequency(data: Dataset, team: str, game_index: int = 1) -> dict[str, Counter]:
    """How often they took each champion per role in a comparable fearless position."""
    bucket = _bucket(game_index)
    frequency: dict[str, Counter] = {r: Counter() for r in ROLES}
    for game in data.games_of(team):
        if _bucket(game.get("gameIndex", 1)) != bucket:
            continue
        for pick in data.picks_of(game, team):
            role = pick.get("role") or data.champion(pick["champion"])["role"]
            frequency.setdefault(role, Counter())[pick["champion"]] += 1
    return frequency


def tendency_scores(data: Dataset, team: str, role: str, locked: set[str],
                    game_index: int = 1, frequency: dict[str, Counter] | None = None) -> dict[str, float]:
    frequency = frequency if frequency is not None else role_frequency(data, team, game_index)
    role_counts = frequency.get(role, Counter())
    total = sum(role_counts.values()) or 1
    scores: dict[str, float] = {}
    for cid, champ in data.champions.items():
        if champ["role"] != role or cid in locked:
            continue
        scores[cid] = (TENDENCY_WEIGHTS["frequency"] * (role_counts[cid] / total)
                       + TENDENCY_WEIGHTS["comfort"] * data.comfort_of(team, role, cid)
                       + TENDENCY_WEIGHTS["power"] * champ["power"])
    return scores


def likely_draft(data: Dataset, team: str, game_index: int, locked: set[str],
                 excluded: str | None = None) -> list[dict]:
    """Their most likely five-pick draft under fearless locking."""
    frequency = role_frequency(data, team, game_index)
    taken = set(locked) | ({excluded} if excluded else set())
    draft: list[dict] = []
    for role in ROLES:
        scores = tendency_scores(data, team, role, taken, game_index, frequency)
        if not scores:
            continue
        cid = max(scores, key=scores.get)
        draft.append({"team": team, "champion": cid, "role": role,
                      "score": round(scores[cid], 3),
                      "comfort": round(data.comfort_of(team, role, cid), 3)})
        taken.add(cid)
    return draft


def win_probability(data: Dataset, model: Model, our_team: str, opponent: str,
                    blue_side: bool = True, locked: set[str] | None = None,
                    game_index: int = 1, excluded: str | None = None,
                    our_draft: list[dict] | None = None) -> float:
    locked = set(locked or set())
    ours = our_draft or likely_draft(data, our_team, game_index, locked)
    theirs = likely_draft(data, opponent, game_index, locked, excluded=excluded)
    blue_picks, red_picks = (ours, theirs) if blue_side else (theirs, ours)
    p_blue = model.probability(features_for(data, blue_picks, red_picks, our_team, opponent))
    return p_blue if blue_side else 1 - p_blue


def ban_impact(data: Dataset, model: Model, our_team: str, opponent: str,
               champion: str, game_index: int = 1, locked: set[str] | None = None,
               our_draft: list[dict] | None = None) -> dict:
    """Expected swing for us if ``champion`` is banned in this game."""
    locked = set(locked or set())
    freq = role_frequency(data, opponent, game_index)
    base_their = likely_draft(data, opponent, game_index, locked)
    with_ban_their = likely_draft(data, opponent, game_index, locked, excluded=champion)

    base = win_probability(data, model, our_team, opponent, True, locked, game_index,
                           our_draft=our_draft)
    after = win_probability(data, model, our_team, opponent, True, locked, game_index,
                            excluded=champion, our_draft=our_draft)

    champ = data.champion(champion)
    role = champ["role"]
    before_pick = next((p for p in base_their if p["role"] == role), None)
    after_pick = next((p for p in with_ban_their if p["role"] == role), None)
    replacement = None
    if after_pick and before_pick and after_pick["champion"] != champion:
        replacement = {
            "champion": after_pick["champion"],
            "name": data.champion(after_pick["champion"])["name"],
            "comfortBefore": before_pick["comfort"],
            "comfortAfter": after_pick["comfort"],
            "comfortDelta": round((after_pick["comfort"] - before_pick["comfort"]) * 100, 1),
        }

    games = data.games_of(opponent)
    picks = sum(1 for g in games for p in data.picks_of(g, opponent) if p["champion"] == champion)
    bans = sum(1 for g in games for b in data.bans_of(g, data.opponent_of(g, opponent))
               if b["champion"] == champion)
    return {
        "champion": champion,
        "name": champ["name"],
        "role": role,
        "baselineWinProbability": round(base, 3),
        "winProbabilityWithBan": round(after, 3),
        "deltaPct": round((after - base) * 100, 1),
        "theirPickRate": round(picks / len(games) * 100, 1) if games else 0.0,
        "replacement": replacement,
        "evidence": {
            "gamesAnalyzed": len(games),
            "picks": picks,
            "bansByOpponents": bans,
            "pickRate": round(picks / len(games) * 100, 1) if games else 0.0,
            "comfort": round(data.comfort_of(opponent, role, champion), 2),
            "frequencyScore": round(freq.get(role, Counter()).get(champion, 0) / max(1, sum(freq.get(role, Counter()).values())), 3),
        },
    }


def rank_bans(data: Dataset, model: Model, our_team: str, opponent: str,
              game_index: int = 1, per_role: int = 2, games_in_series: int = 3,
              locked: set[str] | None = None) -> list[dict]:
    """Rank bans that change the draft.

    A ban only moves the board if it removes a champion the opponent would
    otherwise take, so candidates are their top picks per role (``per_role``
    deep). The result explains the counter-intuitive cases too: banning a
    champion they do *not* default to scores 0, and banning their comfort pick
    can even score negative when the replacement is a better fit.
    """
    locked = set(locked or set())
    frequency = role_frequency(data, opponent, game_index)
    candidates: dict[str, int] = {}
    for role in ROLES:
        scores = tendency_scores(data, opponent, role, locked, game_index, frequency)
        ranked = sorted(scores, key=scores.get, reverse=True)
        for rank, cid in enumerate(ranked[:per_role], start=1):
            candidates.setdefault(cid, rank)
    results = []
    for cid, rank in candidates.items():
        impact = ban_impact(data, model, our_team, opponent, cid, game_index, locked)
        impact["theirRankInRole"] = rank
        series = series_ban_value(data, model, our_team, opponent, cid,
                                  games_in_series=games_in_series, locked=locked)
        impact["series"] = series
        results.append(impact)
    results.sort(key=lambda r: (-r["series"]["seriesDeltaPct"], -r["deltaPct"], r["theirRankInRole"]))
    return results


def series_ban_value(data: Dataset, model: Model, our_team: str, opponent: str,
                     champion: str, games_in_series: int = 3,
                     locked: set[str] | None = None) -> dict:
    """What a ban is worth across a whole series.

    Under fearless rules a ban is not a one-game choice: in ``hard`` mode the
    banned champion is unavailable for the rest of the series. DraftDesk prices
    that by scoring their likely draft for every game of the series with and
    without the champion in the pool.
    """
    locked = set(locked or set())
    per_game = []
    base_total = 0.0
    ban_total = 0.0
    for index in range(1, games_in_series + 1):
        base = win_probability(data, model, our_team, opponent, True, locked, index)
        after = win_probability(data, model, our_team, opponent, True, locked, index, excluded=champion)
        base_total += base
        ban_total += after
        per_game.append({"gameIndex": index,
                         "baseline": round(base, 3),
                         "withBan": round(after, 3),
                         "deltaPct": round((after - base) * 100, 1)})
    n = max(1, games_in_series)
    return {
        "seriesDeltaPct": round((ban_total - base_total) / n * 100, 1),
        "avgBaseline": round(base_total / n, 3),
        "avgWithBan": round(ban_total / n, 3),
        "gamesInSeries": games_in_series,
        "perGame": per_game,
    }
