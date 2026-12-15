# Methodology

What DraftDesk measures, how each number is produced, and where its limits are.
Everything here is reproducible from the repository.

## 1. The problem

A coach preparing a series juggles three spreadsheets: last week's pick/ban
notes, a champion-pool sheet per player, and a fearless-pool tracker that breaks
the moment the series goes to game 4. The decisions that follow are:
*what do they open with, what do they actually have left in game 3, and which
ban changes the draft?*

DraftDesk answers those three questions from one telemetry file and keeps the
evidence attached to each answer.

## 2. Data schema

`data/sample-scouting.json` (synthetic sample) and any real telemetry file use
the same shape:

```jsonc
{
  "meta":  { "teams": [{"id": "c9", "name": "Cloud9"}], "patches": ["26.01"], "synthetic": true },
  "champions": [{ "id": "sejuani", "name": "Sejuani", "role": "JUNGLE",
                  "archetype": "engage", "power": 0.64 }],
  "players":  [{ "id": "c9-jungle", "team": "c9", "role": "JUNGLE", "name": "Kestrel" }],
  "comfort":  { "c9-jungle": { "sejuani": 0.91, "vi": 0.72 } },
  "games": [{
    "id": "g001", "seriesId": "vanguard-s1", "gameIndex": 1, "format": "BO3",
    "patch": "26.01", "date": "2026-10-02", "blue": "vanguard", "red": "c9",
    "winner": "c9", "firstBlood": "c9", "firstDragon": "c9",
    "dragonsBlue": 2, "dragonsRed": 3, "heralds": 1,
    "baronsBlue": 0, "baronsRed": 1, "lengthMin": 31,
    "picks": [{ "team": "c9", "champion": "sejuani", "role": "JUNGLE" }],
    "bans":  [{ "team": "vanguard", "champion": "vi" }]
  }]
}
```

`comfort` is the per-player proficiency on a champion in 0–1. If a real feed has
no proficiency column, use lane win rate or games played as a proxy and say so
in the brief; the pipeline only requires a number in that range.

**Mapping GRID telemetry:** one row per game carries `gameId`, `startTime`,
`patch`, `blueTeamId`, `redTeamId`, `winner`, and per-player champion + role.
Group rows into series with the tournament/playoff match id, then number games
inside the series — that becomes `seriesId`/`gameIndex`. Objective and first-blood
counters come from the same match summary. Nothing else in DraftDesk assumes the
sample's provenance.

## 3. Fearless rules

* `hard` — a champion banned **or** picked in an earlier game of the series is
  unavailable for the rest of the series.
* `soft` — only champions that were *picked* are locked; bans may repeat.

`draftdesk/fearless.py` implements both and validates historical series
(`validate_series` returns the exact games that break the rule). `web/js/engine.js`
implements the same predicates for the live board; `tests/test_draftdesk.py` and
`web/tests/engine.test.mjs` pin both. In a Bo5 under hard fearless the legal pool
falls by up to 20 champions per game — 120 → 100 → 80 → 60 → 40 in the sample.

## 4. Tendencies

Per opponent, from their own games only:

| Metric | Definition |
| --- | --- |
| Pick rate | picks of that champion ÷ their games |
| Contested rate | (picks + bans by the opponent of that champion) ÷ games |
| First rotation | champions among their first three picks, as a share of games |
| Pool pressure | games bucketed by fearless position (G1, G2, G3+): win rate, unique champions, **average player comfort on their own picks** |
| Ban response | their win rate in games where the champion was banned, vs their win rate in the other games, with `n` and a confidence label |
| Macro | blue/red split, first blood, first dragon, average length (G1–G2 vs G3+) |

The pool-pressure comfort number is the one coaches respond to: it is the
measurable version of "they run out of comfort picks in game 3".

## 5. Win-probability model

Logistic model over five features, all computed as *blue minus red* except side:

| Feature | Definition |
| --- | --- |
| `strength` | Σ champion power × (0.55 + 0.9 × player comfort), over the five picks |
| `synergy` | documented composition pairs present (frontline+engage, poke+peel, …) |
| `counter` | archetype matchup score between the two compositions, normalised |
| `diversity` | distinct archetypes ÷ 5 |
| `side` | 1 for blue |

`p(blue wins) = σ(intercept + Σ wᵢ·featureᵢ)`. Training is batch gradient descent
on log-loss with L2, split by **series** (not by game) so no series leaks across
the split. The sample run: 150 games, 30 train / 10 holdout series, holdout
accuracy 0.85 against a 0.625 majority baseline, Brier 0.14. Coefficients ship in
`web/data/model.json` — the app displays them in the contribution breakdown, so a
coach can see *why* the number moved instead of trusting a gauge.

## 6. Ban value (the counterfactual)

A ban only matters if it removes a champion the opponent would otherwise take.
So:

1. Build **their most likely draft** role by role: the champion maximising
   `3.0 × frequency in this fearless position + 3.0 × player comfort + 0.8 × power`.
2. Build **our most likely draft** the same way.
3. Score both drafts with the model — baseline.
4. Remove the candidate champion from the pool, rebuild their draft, score again.
5. **Series swing** repeats this for every game of the series under hard
   fearless, where a ban in game 1 stays banned in games 2–5, and reports the
   average change.

Candidates are the opponent's top two champions per role, so the list contains
only bans that can move the board. Negative values are reported too: banning a
champion their replacement covers better *helps them*, and hiding that would make
the tool worse than a spreadsheet.

## 7. Evidence and confidence

Every recommendation carries `gamesAnalyzed`, `picks`, `bansByOpponents`, the
player's comfort on the champion, and their rank in role. Confidence is
`n ≥ 20 → high`, `n ≥ 8 → medium`, else `low`. The app renders the label next to
the number; the brief prints the counts.

## 8. Limitations

- Synthetic sample: the shipped numbers demonstrate the method, not the real
  league. Point `--data` at GRID-derived telemetry to get real numbers.
- One-draft counterfactual: opponents adapt; the tool prices a ban, it does not
  play the series.
- Champion `power` is a scalar estimate from the sample's ground truth. On real
  data, derive it from patch win rate or draft-position value and document it.
- No vision/warding model: the category's "supporting macro context" is covered
  by first-blood/dragon/length tendencies, not warding heatmaps.
