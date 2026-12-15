#!/usr/bin/env python3
"""Generate the bundled synthetic scouting dataset used by DraftDesk.

The dataset is deliberately synthetic: no GRID or Riot telemetry is redistributed
with this project. It is produced from a hidden ground-truth model (comfort +
composition archetypes + side) plus noise, so the training pipeline in
tools/train_model.py has a recoverable signal to learn from. Swap in real
telemetry with the same schema (see docs/METHODOLOGY.md) and retrain.

Usage:  python3 tools/gen_sample_data.py [--seed 20261215] [--out data/sample-scouting.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random

ROLES = ["TOP", "JUNGLE", "MID", "BOT", "SUPPORT"]

# (name, role, archetype, power) — real champion names appear as factual data only;
# no Riot artwork or assets are used anywhere in the project.
CHAMPIONS = [
    # TOP
    ("Aatrox", "TOP", "frontline", 0.62), ("Gwen", "TOP", "split", 0.58),
    ("Jax", "TOP", "split", 0.60), ("K'Sante", "TOP", "frontline", 0.63),
    ("Renekton", "TOP", "dive", 0.57), ("Gnar", "TOP", "engage", 0.59),
    ("Rumble", "TOP", "poke", 0.55), ("Ornn", "TOP", "engage", 0.61),
    ("Riven", "TOP", "dive", 0.54), ("Camille", "TOP", "split", 0.56),
    ("Fiora", "TOP", "split", 0.57), ("Darius", "TOP", "frontline", 0.53),
    ("Gragas", "TOP", "engage", 0.58), ("Jayce", "TOP", "poke", 0.60),
    ("Kennen", "TOP", "engage", 0.56), ("Malphite", "TOP", "engage", 0.52),
    ("Mordekaiser", "TOP", "frontline", 0.56), ("Poppy", "TOP", "peel", 0.55),
    ("Sett", "TOP", "frontline", 0.57), ("Shen", "TOP", "peel", 0.59),
    ("Sion", "TOP", "frontline", 0.54), ("Urgot", "TOP", "frontline", 0.53),
    ("Yasuo", "TOP", "dive", 0.55), ("Yone", "TOP", "dive", 0.58),
    # JUNGLE
    ("Sejuani", "JUNGLE", "engage", 0.64), ("Vi", "JUNGLE", "pick", 0.60),
    ("Maokai", "JUNGLE", "engage", 0.58), ("Nidalee", "JUNGLE", "poke", 0.53),
    ("Jarvan IV", "JUNGLE", "engage", 0.59), ("Lee Sin", "JUNGLE", "pick", 0.55),
    ("Xin Zhao", "JUNGLE", "dive", 0.56), ("Lillia", "JUNGLE", "scaling", 0.57),
    ("Wukong", "JUNGLE", "engage", 0.58), ("Ivern", "JUNGLE", "peel", 0.52),
    ("Amumu", "JUNGLE", "engage", 0.51), ("Briar", "JUNGLE", "dive", 0.54),
    ("Elise", "JUNGLE", "pick", 0.55), ("Graves", "JUNGLE", "scaling", 0.56),
    ("Hecarim", "JUNGLE", "engage", 0.57), ("Kayn", "JUNGLE", "dive", 0.55),
    ("Kha'Zix", "JUNGLE", "pick", 0.54), ("Kindred", "JUNGLE", "scaling", 0.56),
    ("Nocturne", "JUNGLE", "dive", 0.55), ("Nunu & Willump", "JUNGLE", "engage", 0.53),
    ("Rek'Sai", "JUNGLE", "pick", 0.54), ("Rengar", "JUNGLE", "dive", 0.52),
    ("Trundle", "JUNGLE", "frontline", 0.56), ("Viego", "JUNGLE", "dive", 0.58),
    # MID
    ("Azir", "MID", "scaling", 0.60), ("Orianna", "MID", "peel", 0.62),
    ("Syndra", "MID", "poke", 0.59), ("Ahri", "MID", "pick", 0.58),
    ("Sylas", "MID", "dive", 0.57), ("Taliyah", "MID", "pick", 0.56),
    ("Hwei", "MID", "poke", 0.61), ("Akali", "MID", "dive", 0.55),
    ("Aurora", "MID", "poke", 0.60), ("Viktor", "MID", "scaling", 0.58),
    ("Annie", "MID", "engage", 0.52), ("Cassiopeia", "MID", "scaling", 0.55),
    ("Corki", "MID", "poke", 0.57), ("Ekko", "MID", "dive", 0.56),
    ("Fizz", "MID", "dive", 0.53), ("LeBlanc", "MID", "pick", 0.55),
    ("Lissandra", "MID", "engage", 0.54), ("Lux", "MID", "poke", 0.53),
    ("Qiyana", "MID", "dive", 0.54), ("Ryze", "MID", "scaling", 0.52),
    ("Talon", "MID", "dive", 0.53), ("Twisted Fate", "MID", "pick", 0.55),
    ("Veigar", "MID", "scaling", 0.51), ("Zed", "MID", "dive", 0.54),
    # BOT
    ("Jinx", "BOT", "scaling", 0.61), ("Aphelios", "BOT", "scaling", 0.59),
    ("Varus", "BOT", "poke", 0.58), ("Ashe", "BOT", "pick", 0.57),
    ("Kai'Sa", "BOT", "dive", 0.60), ("Xayah", "BOT", "peel", 0.58),
    ("Zeri", "BOT", "scaling", 0.56), ("Smolder", "BOT", "scaling", 0.54),
    ("Ezreal", "BOT", "poke", 0.57), ("Kalista", "BOT", "engage", 0.55),
    ("Caitlyn", "BOT", "poke", 0.58), ("Draven", "BOT", "dive", 0.56),
    ("Jhin", "BOT", "pick", 0.57), ("Kog'Maw", "BOT", "scaling", 0.53),
    ("Lucian", "BOT", "dive", 0.56), ("Miss Fortune", "BOT", "poke", 0.55),
    ("Nilah", "BOT", "dive", 0.53), ("Samira", "BOT", "dive", 0.54),
    ("Sivir", "BOT", "scaling", 0.55), ("Tristana", "BOT", "dive", 0.55),
    ("Twitch", "BOT", "scaling", 0.54), ("Vayne", "BOT", "split", 0.55),
    ("Ziggs", "BOT", "poke", 0.52), ("Seraphine", "BOT", "peel", 0.51),
    # SUPPORT
    ("Rakan", "SUPPORT", "engage", 0.60), ("Nautilus", "SUPPORT", "engage", 0.59),
    ("Renata Glasc", "SUPPORT", "peel", 0.58), ("Lulu", "SUPPORT", "peel", 0.57),
    ("Rell", "SUPPORT", "engage", 0.61), ("Braum", "SUPPORT", "peel", 0.55),
    ("Alistar", "SUPPORT", "engage", 0.56), ("Milio", "SUPPORT", "peel", 0.54),
    ("Thresh", "SUPPORT", "pick", 0.58), ("Karma", "SUPPORT", "poke", 0.53),
    ("Bard", "SUPPORT", "pick", 0.56), ("Blitzcrank", "SUPPORT", "pick", 0.55),
    ("Janna", "SUPPORT", "peel", 0.54), ("Leona", "SUPPORT", "engage", 0.57),
    ("Morgana", "SUPPORT", "peel", 0.53), ("Nami", "SUPPORT", "peel", 0.55),
    ("Pyke", "SUPPORT", "pick", 0.54), ("Senna", "SUPPORT", "poke", 0.55),
    ("Sona", "SUPPORT", "peel", 0.51), ("Soraka", "SUPPORT", "peel", 0.52),
    ("Taric", "SUPPORT", "peel", 0.53), ("Yuumi", "SUPPORT", "peel", 0.50),
    ("Zilean", "SUPPORT", "peel", 0.54), ("Zyra", "SUPPORT", "poke", 0.53),
]

# Small, documented composition table: (pair of archetypes present) -> bonus.
SYNERGY = {
    ("frontline", "engage"): 0.05,
    ("frontline", "scaling"): 0.04,
    ("engage", "dive"): 0.03,
    ("poke", "peel"): 0.03,
    ("pick", "engage"): 0.03,
    ("scaling", "peel"): 0.04,
    ("split", "pick"): 0.02,
    ("engage", "peel"): 0.02,
}

TEAMS = [
    {"id": "c9", "name": "Cloud9", "players": ["Summit", "Kestrel", "Halo", "Rook", "Wisp"]},
    {"id": "ashfall", "name": "Ashfall", "players": ["Brann", "Yugo", "Mireu", "Sable", "Kite"]},
    {"id": "vanguard", "name": "Vanguard", "players": ["Dorn", "Pike", "Cyrus", "Nell", "Orin"]},
    {"id": "riptide", "name": "Riptide", "players": ["Tarn", "Juno", "Vale", "Corso", "Ember"]},
    {"id": "ironclad", "name": "Ironclad", "players": ["Galt", "Roan", "Isk", "Perrin", "Saya"]},
    {"id": "zenith", "name": "Zenith", "players": ["Volk", "Ari", "Nex", "Lumen", "Dara"]},
]

PATCHES = ["26.01", "26.02", "26.03"]

# Standard competitive draft order (blue side first).
BAN_ORDER = ["blue", "red", "blue", "red", "blue", "red", "blue", "red", "blue", "red"]
PICK_ORDER = ["blue", "red", "red", "blue", "blue", "red", "red", "blue", "blue", "red"]


def build(world_seed: int) -> dict:
    rng = random.Random(world_seed)
    champs = [
        {"id": name.lower().replace(" ", "-").replace("'", ""), "name": name,
         "role": role, "archetype": arch, "power": power}
        for name, role, arch, power in CHAMPIONS
    ]
    by_role = {r: [c for c in champs if c["role"] == r] for r in ROLES}

    players = []
    comfort: dict[str, dict[str, float]] = {}
    for team in TEAMS:
        for role, pname in zip(ROLES, team["players"]):
            pid = f"{team['id']}-{role.lower()}"
            players.append({"id": pid, "name": pname, "team": team["id"], "role": role})
            table = {}
            for c in by_role[role]:
                table[c["id"]] = round(min(0.99, max(0.12, rng.gauss(0.52, 0.21))), 3)
            # two comfort picks (signature champions) per player
            for cid in rng.sample([c["id"] for c in by_role[role]], 2):
                table[cid] = round(min(0.99, table[cid] + rng.uniform(0.22, 0.36)), 3)
            comfort[pid] = table

    # Per-team champion preference by game index (their comfort picks show up early).
    signature = {}
    for team in TEAMS:
        pool = []
        for role in ROLES:
            ids = [c["id"] for c in by_role[role]]
            pool += rng.sample(ids, 2)
        signature[team["id"]] = pool

    games = []
    gid = 0
    date = dt.date(2026, 10, 2)
    for opp in [t for t in TEAMS if t["id"] != "c9"]:
        for series_i, (fmt, n_games) in enumerate([("BO3", 3), ("BO3", 3), ("BO5", 5), ("BO3", 3),
                                                    ("BO5", 5), ("BO3", 3), ("BO5", 5), ("BO3", 3)]):
            series_id = f"{opp['id']}-s{series_i + 1}"
            used: set[str] = set()          # hard fearless: bans + picks locked for the series
            for game_index in range(1, n_games + 1):
                patch = PATCHES[(series_i + game_index) % len(PATCHES)]
                blue, red = ("c9", opp["id"]) if (series_i + game_index) % 2 == 0 else (opp["id"], "c9")
                legal = [c for c in champs if c["id"] not in used]
                picks, bans = draft(rng, legal, by_role, blue, red, comfort, signature, game_index)
                gid += 1
                result = outcome(rng, picks, comfort, blue, red)
                used |= {p["champion"] for p in picks} | {b["champion"] for b in bans}
                games.append({
                    "id": f"g{gid:03d}", "seriesId": series_id, "gameIndex": game_index,
                    "format": fmt, "patch": patch, "date": date.isoformat(),
                    "blue": blue, "red": red, "winner": result["winner"],
                    "firstBlood": result["firstBlood"], "firstDragon": result["firstDragon"],
                    "dragonsBlue": result["dragonsBlue"], "dragonsRed": result["dragonsRed"],
                    "heralds": result["heralds"], "baronsBlue": result["baronsBlue"],
                    "baronsRed": result["baronsRed"], "lengthMin": result["lengthMin"],
                    "picks": picks, "bans": bans,
                })
                date += dt.timedelta(days=3)

    return {
        "meta": {
            "synthetic": True,
            "generated": dt.datetime(2026, 12, 15, 12, 0).isoformat(),
            "seed": world_seed,
            "patches": PATCHES,
            "source": "Synthetic dataset generated by tools/gen_sample_data.py. No GRID/Riot telemetry is redistributed. GRID data can be mapped onto this schema.",
            "teams": [{"id": t["id"], "name": t["name"]} for t in TEAMS],
            "roles": ROLES,
        },
        "champions": champs,
        "players": players,
        "comfort": comfort,
        "games": games,
    }


def score_comp(picks, comfort, side_team):
    """Ground-truth strength of one side's five picks (hidden truth model)."""
    total = 0.0
    archetypes = []
    seen_roles = set()
    for p in picks:
        if p["team"] != side_team:
            continue
        seen_roles.add(p["role"])
        pid = f"{side_team}-{p['role'].lower()}"
        comf = comfort.get(pid, {}).get(p["champion"], 0.5)
        total += p["_power"] * (0.55 + 0.9 * comf)
        archetypes.append(p["_archetype"])
    for (a, b), bonus in SYNERGY.items():
        if a in archetypes and b in archetypes:
            total += bonus
    if len(seen_roles) < 5:
        total -= 0.35 * (5 - len(seen_roles))
    return total


def draft(rng, legal, by_role, blue, red, comfort, signature, game_index):
    picked: list[dict] = []
    banned: list[dict] = []
    pool = [c for c in legal]
    roles_open = {blue: set(ROLES), red: set(ROLES)}

    def choose(team, kind):
        open_roles = roles_open[team] if kind == "pick" else set(ROLES)
        best, best_score = None, -9e9
        for c in pool:
            if c["role"] not in open_roles:
                continue
            pid = f"{team}-{c['role'].lower()}"
            comf = comfort.get(pid, {}).get(c["id"], 0.5)
            score = c["power"] + 1.1 * comf + rng.gauss(0, 0.16)
            if kind == "pick" and c["id"] in signature.get(team, []) and game_index <= 2:
                score += 0.35          # signature picks surface early in a series
            if kind == "ban":
                opp = red if team == blue else blue
                opp_comfort = comfort.get(f"{opp}-{c['role'].lower()}", {}).get(c["id"], 0.0)
                score = 1.2 * opp_comfort + c["power"] + rng.gauss(0, 0.16)
            if score > best_score:
                best, best_score = c, score
        return best

    for side in BAN_ORDER:
        team = blue if side == "blue" else red
        c = choose(team, "ban")
        if c is None:
            continue
        banned.append({"team": team, "champion": c["id"]})
        pool.remove(c)

    for side in PICK_ORDER:
        team = blue if side == "blue" else red
        c = choose(team, "pick")
        if c is None:
            continue
        picked.append({"team": team, "champion": c["id"], "role": c["role"],
                       "_power": c["power"], "_archetype": c["archetype"]})
        roles_open[team].discard(c["role"])
        pool.remove(c)

    for p in picked:
        p.pop("_power", None)
        p.pop("_archetype", None)
    return picked, banned


def outcome(rng, picks, comfort, blue, red):
    # ground truth uses the same strength measure plus a blue-side edge and noise
    lb = dict(picks=[{**p, "_power": power_of(p["champion"]), "_archetype": arch_of(p["champion"])} for p in picks])
    sb = score_comp(lb["picks"], comfort, blue)
    sr = score_comp(lb["picks"], comfort, red)
    margin = (sb - sr) + 0.10 + rng.gauss(0, 0.22)
    winner = blue if margin > 0 else red
    length = max(22, min(46, int(rng.gauss(32, 5))))
    db = rng.randint(1, 4)
    dr = rng.randint(1, 4)
    fb = blue if rng.random() < (0.54 if margin > 0 else 0.46) else red
    fd = blue if rng.random() < (0.55 if margin > 0 else 0.45) else red
    return {
        "winner": winner, "firstBlood": fb, "firstDragon": fd,
        "dragonsBlue": db, "dragonsRed": dr,
        "heralds": rng.randint(0, 2),
        "baronsBlue": max(0, int((sb - sr) * 4 + rng.gauss(0.7, 0.8))),
        "baronsRed": max(0, int((sr - sb) * 4 + rng.gauss(0.7, 0.8))),
        "lengthMin": length,
    }


_POWER = {name: power for name, _, _, power in CHAMPIONS}
_ARCH = {name: arch for name, _, arch, _ in CHAMPIONS}


def power_of(champion_id: str) -> float:
    for name, _, _, power in CHAMPIONS:
        if slug(name) == champion_id:
            return power
    return 0.5


def arch_of(champion_id: str) -> str:
    for name, _, arch, _ in CHAMPIONS:
        if slug(name) == champion_id:
            return arch
    return "engage"


def slug(name: str) -> str:
    return name.lower().replace(" ", "-").replace("'", "")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261215)
    ap.add_argument("--out", default="data/sample-scouting.json")
    args = ap.parse_args()
    data = build(args.seed)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    print(f"wrote {args.out}: {len(data['games'])} games, {len(data['champions'])} champions, "
          f"{len(data['players'])} players")
    assert all(len(g["picks"]) == 10 for g in data["games"]), "draft incomplete"


if __name__ == "__main__":
    main()
