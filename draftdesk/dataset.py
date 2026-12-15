"""Dataset loading, validation and indexing.

The schema is documented in docs/METHODOLOGY.md. GRID telemetry can be mapped
onto it column by column; the bundled file is synthetic and labelled as such.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

ROLES = ("TOP", "JUNGLE", "MID", "BOT", "SUPPORT")


class DatasetError(ValueError):
    """Raised when a telemetry file does not match the schema."""


@dataclass
class Dataset:
    meta: dict[str, Any]
    champions: dict[str, dict]
    players: list[dict]
    comfort: dict[str, dict[str, float]]
    games: list[dict]
    teams: dict[str, str] = field(default_factory=dict)

    # ---- lookups -------------------------------------------------------
    def champion(self, champion_id: str) -> dict:
        try:
            return self.champions[champion_id]
        except KeyError as exc:
            raise DatasetError(f"unknown champion: {champion_id}") from exc

    def comfort_of(self, team_id: str, role: str, champion_id: str) -> float:
        return float(self.comfort.get(f"{team_id}-{role.lower()}", {}).get(champion_id, 0.45))

    def team_name(self, team_id: str) -> str:
        return self.teams.get(team_id, team_id)

    def games_of(self, team_id: str) -> list[dict]:
        return [g for g in self.games if team_id in (g["blue"], g["red"])]

    def picks_of(self, game: dict, team_id: str) -> list[dict]:
        return [p for p in game["picks"] if p["team"] == team_id]

    def bans_of(self, game: dict, team_id: str) -> list[dict]:
        return [b for b in game["bans"] if b["team"] == team_id]

    def opponent_of(self, game: dict, team_id: str) -> str:
        return game["red"] if game["blue"] == team_id else game["blue"]

    def side_of(self, game: dict, team_id: str) -> str:
        return "blue" if game["blue"] == team_id else "red"

    def win(self, game: dict, team_id: str) -> bool:
        return game["winner"] == team_id

    def pool(self, role: str | None = None) -> list[dict]:
        return [c for c in self.champions.values() if role is None or c["role"] == role]


def load(path: str | Path) -> Dataset:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return parse(raw)


def parse(raw: dict) -> Dataset:
    for key in ("meta", "champions", "players", "comfort", "games"):
        if key not in raw:
            raise DatasetError(f"missing top-level key: {key}")

    champions: dict[str, dict] = {}
    for champ in raw["champions"]:
        cid = champ["id"]
        if cid in champions:
            raise DatasetError(f"duplicate champion id: {cid}")
        if champ["role"] not in ROLES:
            raise DatasetError(f"unknown role {champ['role']} for {cid}")
        champions[cid] = champ

    teams = {t["id"]: t.get("name", t["id"]) for t in raw["meta"].get("teams", [])}
    games = list(raw["games"])
    for game in games:
        for key in ("id", "blue", "red", "winner", "picks", "bans"):
            if key not in game:
                raise DatasetError(f"game {game.get('id', '?')} missing {key}")
        for pick in game["picks"]:
            if pick["champion"] not in champions:
                raise DatasetError(f"game {game['id']} picks unknown champion {pick['champion']}")
            if pick["team"] not in (game["blue"], game["red"]):
                raise DatasetError(f"game {game['id']} pick for team not in game")
        for ban in game["bans"]:
            if ban["champion"] not in champions:
                raise DatasetError(f"game {game['id']} bans unknown champion {ban['champion']}")
        winners = {game["blue"], game["red"]}
        if game["winner"] not in winners:
            raise DatasetError(f"game {game['id']} winner not in game")

    return Dataset(
        meta=raw["meta"],
        champions=champions,
        players=raw["players"],
        comfort=raw["comfort"],
        games=games,
        teams=teams,
    )


def team_ids(data: Dataset) -> list[str]:
    seen: list[str] = []
    for game in data.games:
        for team in (game["blue"], game["red"]):
            if team not in seen:
                seen.append(team)
    return seen


def iter_picks(games: Iterable[dict], team_id: str) -> Iterable[dict]:
    for game in games:
        for pick in game["picks"]:
            if pick["team"] == team_id:
                yield {**pick, "gameId": game["id"], "gameIndex": game.get("gameIndex", 1),
                       "patch": game.get("patch"), "won": game["winner"] == team_id}
