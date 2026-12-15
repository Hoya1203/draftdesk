"""Fearless draft rules: what is still legal in game N of a series.

Two modes are supported, because leagues differ:

* ``hard`` — every champion banned or picked in an earlier game of the series is
  locked for the rest of the series (the strictest reading, used by LCK/LPL
  fearless series and by the draft board by default).
* ``soft`` — only champions that were *picked* are locked; bans stay repeatable.

Both are modelled here and re-implemented in the browser app
(web/js/engine.js); tests/test_fearless.py and web/tests/index.html pin the
two implementations to the same expectations.
"""
from __future__ import annotations

from collections import defaultdict

from .dataset import Dataset, DatasetError

MODES = ("hard", "soft")


def used_in_game(game: dict, mode: str = "hard") -> set[str]:
    """Champions that become unavailable after this game was played."""
    used = {p["champion"] for p in game["picks"]}
    if mode == "hard":
        used |= {b["champion"] for b in game["bans"]}
    return used


def series_groups(data: Dataset, team_id: str | None = None) -> dict[str, list[dict]]:
    """Games grouped by seriesId, each list ordered by game index."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for game in data.games:
        if team_id and team_id not in (game["blue"], game["red"]):
            continue
        groups[game["seriesId"]].append(game)
    return {sid: sorted(games, key=lambda g: g.get("gameIndex", 1)) for sid, games in groups.items()}


def locked_before(data: Dataset, series: list[dict], game_index: int, mode: str = "hard") -> set[str]:
    """Champions unavailable at the start of ``game_index`` in this series."""
    if mode not in MODES:
        raise DatasetError(f"unknown fearless mode: {mode}")
    locked: set[str] = set()
    for game in series:
        if game.get("gameIndex", 1) < game_index:
            locked |= used_in_game(game, mode)
    return locked


def legal_pool(data: Dataset, series: list[dict], game_index: int, mode: str = "hard") -> list[str]:
    locked = locked_before(data, series, game_index, mode)
    return sorted(cid for cid in data.champions if cid not in locked)


def pool_timeline(data: Dataset, series: list[dict], mode: str = "hard") -> list[dict]:
    """How the legal champion pool shrinks across one series."""
    timeline = []
    total = len(data.champions)
    for game in series:
        index = game.get("gameIndex", 1)
        locked = locked_before(data, series, index, mode)
        timeline.append({
            "gameIndex": index,
            "gameId": game["id"],
            "locked": len(locked),
            "pool": total - len(locked),
            "poolPct": round((total - len(locked)) / total * 100, 1),
            "newlyLocked": sorted(used_in_game(game, mode)),
        })
    return timeline


def validate_series(series: list[dict], mode: str = "hard") -> list[str]:
    """Rule violations inside one series (empty list means the series is legal)."""
    violations: list[str] = []
    seen: set[str] = set()
    for game in sorted(series, key=lambda g: g.get("gameIndex", 1)):
        used = used_in_game(game, mode)
        overlap = used & seen
        if overlap:
            violations.append(
                f"{game['id']} (game {game.get('gameIndex', 1)}) reuses {sorted(overlap)} already locked"
            )
        seen |= used
    return violations


def role_pool_after(data: Dataset, locked: set[str]) -> dict[str, int]:
    """How many champions per role are still available — the number a coach
    actually cares about in game 4 of a fearless series."""
    counts = {role: 0 for role in ("TOP", "JUNGLE", "MID", "BOT", "SUPPORT")}
    for cid, champ in data.champions.items():
        if cid not in locked:
            counts[champ["role"]] += 1
    return counts
