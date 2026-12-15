"""Opponent tendency analytics.

Everything a coach asks before a series, answered from the telemetry:

* what they pick and ban, and how often (with sample size attached),
* what they open with in the first rotation,
* how their champion pool behaves once fearless rules bite (game 3/4/5),
* how much a ban costs them, measured on games where it actually happened,
* their early-game macro signature (first blood, first dragon, side).
"""
from __future__ import annotations

from collections import Counter, defaultdict

from .dataset import Dataset, iter_picks


def _bucket(game_index: int) -> str:
    """G1 (their scripted opener) vs G2 vs G3+ (pool pressure)."""
    if game_index <= 1:
        return "G1"
    if game_index == 2:
        return "G2"
    return "G3+"


def team_summary(data: Dataset, team_id: str) -> dict:
    games = data.games_of(team_id)
    wins = sum(1 for g in games if data.win(g, team_id))
    series = {g["seriesId"] for g in games}
    patches = sorted({g.get("patch", "?") for g in games})
    return {
        "teamId": team_id,
        "teamName": data.team_name(team_id),
        "games": len(games),
        "series": len(series),
        "wins": wins,
        "winRate": round(wins / len(games) * 100, 1) if games else 0.0,
        "patches": patches,
        "lastGame": max((g["date"] for g in games), default=None),
    }


def champion_table(data: Dataset, team_id: str, role: str | None = None) -> list[dict]:
    """Pick/ban table per champion, with the evidence a coach needs."""
    games = data.games_of(team_id)
    total = len(games)
    picks: Counter[str] = Counter()
    bans_against: Counter[str] = Counter()
    wins: Counter[str] = Counter()
    by_game_index: dict[str, Counter] = defaultdict(Counter)
    last_seen: dict[str, str] = {}

    for game in games:
        for pick in data.picks_of(game, team_id):
            cid = pick["champion"]
            picks[cid] += 1
            by_game_index[_bucket(game.get("gameIndex", 1))][cid] += 1
            last_seen[cid] = max(last_seen.get(cid, ""), game["date"])
            if data.win(game, team_id):
                wins[cid] += 1
        for ban in data.bans_of(game, data.opponent_of(game, team_id)):
            bans_against[ban["champion"]] += 1

    rows = []
    for cid, count in picks.items():
        champ = data.champion(cid)
        if role and champ["role"] != role:
            continue
        player_comfort = max(
            (data.comfort_of(team_id, r, cid) for r in (champ["role"],)),
            default=0.0,
        )
        rows.append({
            "champion": cid,
            "name": champ["name"],
            "role": champ["role"],
            "archetype": champ["archetype"],
            "power": champ["power"],
            "picks": count,
            "pickRate": round(count / total * 100, 1) if total else 0.0,
            "bansAgainst": bans_against[cid],
            "contestedRate": round((count + bans_against[cid]) / total * 100, 1) if total else 0.0,
            "wins": wins[cid],
            "winRate": round(wins[cid] / count * 100, 1) if count else 0.0,
            "comfort": round(player_comfort, 2),
            "byGameIndex": {k: by_game_index[k][cid] for k in ("G1", "G2", "G3+")},
            "lastSeen": last_seen.get(cid),
        })
    rows.sort(key=lambda r: (r["picks"], r["bansAgainst"]), reverse=True)
    return rows


def first_rotation(data: Dataset, team_id: str, size: int = 3) -> list[dict]:
    """The three champions they reach for first — their scripted opener."""
    games = data.games_of(team_id)
    rotation = Counter()
    for game in games:
        picks = data.picks_of(game, team_id)
        order = {p["champion"]: i for i, p in enumerate(game["picks"])}
        picks = sorted(picks, key=lambda p: order[p["champion"]])
        for pick in picks[:size]:
            rotation[pick["champion"]] += 1
    total = len(games) or 1
    out = []
    for cid, count in rotation.most_common(10):
        champ = data.champion(cid)
        out.append({
            "champion": cid, "name": champ["name"], "role": champ["role"],
            "count": count, "share": round(count / total * 100, 1),
        })
    return out


def pool_pressure(data: Dataset, team_id: str) -> dict:
    """How their pool and their results move once fearless rules bite."""
    buckets: dict[str, dict] = {}
    for bucket in ("G1", "G2", "G3+"):
        games = [g for g in data.games_of(team_id) if _bucket(g.get("gameIndex", 1)) == bucket]
        if not games:
            continue
        champion_counts = Counter()
        comforts = []
        for game in games:
            own = data.picks_of(game, team_id)
            champion_counts.update(p["champion"] for p in own)
            for pick in own:
                role = pick.get("role") or data.champion(pick["champion"])["role"]
                comforts.append(data.comfort_of(team_id, role, pick["champion"]))
        wins = sum(1 for g in games if data.win(g, team_id))
        buckets[bucket] = {
            "games": len(games),
            "wins": wins,
            "winRate": round(wins / len(games) * 100, 1),
            "uniqueChampions": len(champion_counts),
            "avgComfort": round(sum(comforts) / len(comforts), 3) if comforts else 0.0,
            "repeatRate": round(
                sum(1 for c, n in champion_counts.items() if n > 1) / max(1, len(champion_counts)) * 100, 1
            ),
            "topChampions": [{"champion": c, "name": data.champion(c)["name"], "picks": n}
                             for c, n in champion_counts.most_common(5)],
        }
    return buckets


def side_and_macro(data: Dataset, team_id: str) -> dict:
    games = data.games_of(team_id)
    blue = [g for g in games if data.side_of(g, team_id) == "blue"]
    red = [g for g in games if data.side_of(g, team_id) == "red"]

    def wr(subset):
        return round(sum(1 for g in subset if data.win(g, team_id)) / len(subset) * 100, 1) if subset else 0.0

    first_blood = sum(1 for g in games if g.get("firstBlood") == team_id)
    first_dragon = sum(1 for g in games if g.get("firstDragon") == team_id)
    early = [g for g in games if g.get("gameIndex", 1) <= 2]
    late = [g for g in games if g.get("gameIndex", 1) >= 3]
    return {
        "blue": {"games": len(blue), "winRate": wr(blue)},
        "red": {"games": len(red), "winRate": wr(red)},
        "firstBloodPct": round(first_blood / len(games) * 100, 1) if games else 0.0,
        "firstDragonPct": round(first_dragon / len(games) * 100, 1) if games else 0.0,
        "avgLengthMin": round(sum(g.get("lengthMin", 0) for g in games) / len(games), 1) if games else 0.0,
        "avgLengthEarlySeries": round(sum(g.get("lengthMin", 0) for g in early) / len(early), 1) if early else 0.0,
        "avgLengthLateSeries": round(sum(g.get("lengthMin", 0) for g in late) / len(late), 1) if late else 0.0,
    }


def ban_response(data: Dataset, team_id: str) -> dict:
    """What actually happened when their signature picks were banned.

    This is the coach's real question — "if we ban X, does their game change?" —
    answered from games where X was banned (sample size shown, never hidden).
    """
    table = champion_table(data, team_id)
    games = data.games_of(team_id)
    baseline_wins = sum(1 for g in games if data.win(g, team_id))
    baseline = baseline_wins / len(games) * 100 if games else 0.0
    out = []
    for row in table[:8]:
        cid = row["champion"]
        with_ban = [g for g in games if any(b["champion"] == cid for b in data.bans_of(g, data.opponent_of(g, team_id)))]
        without = [g for g in games if g not in with_ban]
        if not with_ban:
            continue
        wr_ban = sum(1 for g in with_ban if data.win(g, team_id)) / len(with_ban) * 100
        wr_no = sum(1 for g in without if data.win(g, team_id)) / len(without) * 100 if without else baseline
        out.append({
            "champion": cid,
            "name": row["name"],
            "role": row["role"],
            "gamesBanned": len(with_ban),
            "winRateWhenBanned": round(wr_ban, 1),
            "winRateOtherwise": round(wr_no, 1),
            "delta": round(wr_banned_delta(wr_ban, wr_no), 1),
            "confidence": confidence(len(with_ban)),
        })
    out.sort(key=lambda r: r["delta"])
    return {"baselineWinRate": round(baseline, 1), "games": len(games), "bans": out}


def wr_banned_delta(wr_ban: float, wr_no: float) -> float:
    return wr_ban - wr_no


def confidence(n: int) -> str:
    if n >= 20:
        return "high"
    if n >= 8:
        return "medium"
    return "low"


def opponent_report(data: Dataset, team_id: str) -> dict:
    """Everything the app renders on the Scouting tab."""
    picked = Counter()
    for pick in iter_picks(data.games_of(team_id), team_id):
        picked[pick["role"]] += 1
    return {
        "summary": team_summary(data, team_id),
        "champions": champion_table(data, team_id),
        "firstRotation": first_rotation(data, team_id),
        "poolPressure": pool_pressure(data, team_id),
        "macro": side_and_macro(data, team_id),
        "banResponse": ban_response(data, team_id),
        "rolePicks": dict(picked),
    }
