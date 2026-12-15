"""Draft win-probability model.

A small, transparent logistic model over five features a draft coach can reason
about. It is trained on the bundled telemetry (or on GRID data mapped to the same
schema) by ``tools/train_model.py`` and exported to ``web/data/model.json``; the
browser app applies the same coefficients at draft time.

Features (all "blue minus red" except side):

* ``strength`` — champion power weighted by the player's comfort on it
* ``synergy``  — documented composition pairs (frontline+engage, poke+peel, ...)
* ``counter``  — archetype matchup score
* ``diversity`` — distinct archetypes in the composition (breadth beats a one-note comp)
* ``side``     — blue-side indicator (objective priority / first pick)
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .dataset import Dataset

FEATURES = ("strength", "synergy", "counter", "diversity", "side")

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

# Which archetype punishes which (small, deliberately simple domain table).
COUNTER = {
    ("engage", "poke"): 0.05,
    ("dive", "poke"): 0.05,
    ("poke", "engage"): -0.02,
    ("scaling", "engage"): -0.03,
    ("peel", "dive"): 0.04,
    ("pick", "scaling"): 0.04,
    ("split", "frontline"): 0.02,
    ("frontline", "split"): -0.01,
}


@dataclass
class Model:
    intercept: float
    weights: dict[str, float]
    metrics: dict

    def score(self, features: dict[str, float]) -> float:
        total = self.intercept + sum(self.weights[name] * features[name] for name in FEATURES)
        return total

    def probability(self, features: dict[str, float]) -> float:
        return 1.0 / (1.0 + math.exp(-self.score(features)))

    def to_dict(self) -> dict:
        return {"intercept": self.intercept, "weights": self.weights, "metrics": self.metrics}

    @classmethod
    def from_dict(cls, raw: dict) -> "Model":
        return cls(intercept=float(raw["intercept"]), weights={k: float(v) for k, v in raw["weights"].items()},
                   metrics=raw.get("metrics", {}))


def strength(picks: Iterable[dict], data: Dataset, team: str) -> float:
    total = 0.0
    for pick in picks:
        champ = data.champion(pick["champion"])
        comfort = data.comfort_of(team, pick.get("role") or champ["role"], pick["champion"])
        total += champ["power"] * (0.55 + 0.9 * comfort)
    return total


def synergy(picks: Iterable[dict], data: Dataset) -> float:
    archetypes = [data.champion(p["champion"])["archetype"] for p in picks]
    total = 0.0
    for (a, b), bonus in SYNERGY.items():
        if a in archetypes and b in archetypes:
            total += bonus
    return total


def counter(ours: list[dict], theirs: list[dict], data: Dataset) -> float:
    our_arch = [data.champion(p["champion"])["archetype"] for p in ours]
    their_arch = [data.champion(p["champion"])["archetype"] for p in theirs]
    total = 0.0
    for a in our_arch:
        for b in their_arch:
            total += COUNTER.get((a, b), 0.0)
    return total / max(1, len(our_arch) * len(their_arch)) * 25


def diversity(picks: Iterable[dict], data: Dataset) -> float:
    """Distinct archetypes in the composition, scaled to 0-1."""
    archetypes = {data.champion(p["champion"])["archetype"] for p in picks}
    return len(archetypes) / 5.0


def features_for(data: Dataset, blue_picks: list[dict], red_picks: list[dict], blue: str, red: str) -> dict:
    return {
        "strength": strength(blue_picks, data, blue) - strength(red_picks, data, red),
        "synergy": synergy(blue_picks, data) - synergy(red_picks, data),
        "counter": counter(blue_picks, red_picks, data) - counter(red_picks, blue_picks, data),
        "diversity": diversity(blue_picks, data) - diversity(red_picks, data),
        "side": 1.0,
    }


def features_of_game(data: Dataset, game: dict) -> dict:
    return features_for(data, data.picks_of(game, game["blue"]), data.picks_of(game, game["red"]),
                        game["blue"], game["red"])


def fit(rows: list[tuple[dict, int]], epochs: int = 4000, lr: float = 0.35, l2: float = 1e-3) -> Model:
    """Batch gradient descent on log-loss. ``rows`` is (features, label) pairs,
    label 1 when blue won."""
    weights = {name: 0.0 for name in FEATURES}
    intercept = 0.0
    n = len(rows)
    for _ in range(epochs):
        grad = {name: 0.0 for name in FEATURES}
        g_intercept = 0.0
        for feats, label in rows:
            z = intercept + sum(weights[k] * feats[k] for k in FEATURES)
            pred = 1.0 / (1.0 + math.exp(-z))
            err = pred - label
            g_intercept += err
            for name in FEATURES:
                grad[name] += err * feats[name]
        intercept -= lr * g_intercept / n
        for name in FEATURES:
            weights[name] -= lr * (grad[name] / n + l2 * weights[name])
    return Model(intercept=intercept, weights={k: round(v, 4) for k, v in weights.items()}, metrics={})


def evaluate(model: Model, rows: list[tuple[dict, int]]) -> dict:
    if not rows:
        return {}
    correct = 0
    brier = 0.0
    logloss = 0.0
    for feats, label in rows:
        p = model.probability(feats)
        correct += (p >= 0.5) == bool(label)
        brier += (p - label) ** 2
        logloss -= label * math.log(max(p, 1e-9)) + (1 - label) * math.log(max(1 - p, 1e-9))
    n = len(rows)
    base = sum(label for _, label in rows) / n
    return {
        "games": n,
        "accuracy": round(correct / n, 3),
        "brier": round(brier / n, 4),
        "logLoss": round(logloss / n, 4),
        "baseline": round(max(base, 1 - base), 3),
    }


def train(data: Dataset, seed: int = 7) -> tuple[Model, dict]:
    """Fit on series-level splits so a series never appears in both halves."""
    import random

    series = sorted({g["seriesId"] for g in data.games})
    rng = random.Random(seed)
    rng.shuffle(series)
    cut = max(1, int(len(series) * 0.75))
    train_ids, holdout_ids = set(series[:cut]), set(series[cut:])

    def rows_for(ids):
        out = []
        for game in data.games:
            if game["seriesId"] in ids:
                out.append((features_of_game(data, game), 1 if game["winner"] == game["blue"] else 0))
        return out

    train_rows = rows_for(train_ids)
    holdout_rows = rows_for(holdout_ids)
    model = fit(train_rows)
    metrics = {
        "train": evaluate(model, train_rows),
        "holdout": evaluate(model, holdout_rows),
        "features": list(FEATURES),
        "split": {"trainSeries": len(train_ids), "holdoutSeries": len(holdout_ids)},
        "synthetic": bool(data.meta.get("synthetic")),
    }
    model.metrics = metrics
    return model, metrics


def save(model: Model, path: str | Path) -> None:
    Path(path).write_text(json.dumps(model.to_dict(), indent=1), encoding="utf-8")


def load(path: str | Path) -> Model:
    return Model.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
