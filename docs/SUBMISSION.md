# Devpost submission copy — DraftDesk (Cloud9 x JetBrains 2026)

## Category

Category 2 — LoL Macro Scouting & Draft Management System

## Elevator line (project name)

**DraftDesk — the fearless draft war room**

## Links

- Live demo: https://draftdesk-300.pages.dev/
- Code: https://github.com/Hoya1203/draftdesk
- Video (2:29, public): https://youtu.be/7y77VLKfCYk
- AI workflow story (bonus): https://github.com/Hoya1203/draftdesk/blob/main/AI_SHOWCASE.md
- Methodology: https://github.com/Hoya1203/draftdesk/blob/main/docs/METHODOLOGY.md

## What it does

DraftDesk replaces the three spreadsheets a League coach carries into a series
with one board that understands fearless rules.

**1. A draft board that knows fearless.**
The board runs the professional order — six bans, six picks, four bans, four
picks — and locks every champion banned or picked in an earlier game of the
series. Hard fearless (bans + picks) and soft fearless (picks only) are both
modelled, and the legal pool counter updates as the series moves: 120 → 100 → 80.
The pool and each side's remaining best options are always visible, so the coach
sees what is *left*, not just what was taken.

**2. Ban value priced across the series, not across a champion tier list.**
DraftDesk rebuilds the opponent's most likely pick for every role from their own
telemetry (pick frequency in the same fearless position + player comfort +
champion strength), removes the candidate champion, and scores both drafts with a
logistic win-probability model. Because a hard-fearless ban in game 1 stays banned
for the rest of the series, the value is reported as a **series swing** with the
game-1 swing beside it, plus the pivot the opponent is forced onto
("ban Lissandra: +5.6% across a Bo3, they fall back to Talon, 14 comfort points
below"). Bans that *help* the opponent are reported too — a recommendation tool
that hides negative results is worse than a spreadsheet.

**3. A scouting report and a brief, with the evidence attached.**
Every opponent number carries its sample size and a confidence label
(n < 8 = low). The report covers first rotation, pool pressure by fearless
position (their average comfort on their own picks falls 0.84 → 0.62 from game 1
to game 3+, which is the game to stretch), measured ban response, side split and
early-game macro signature. The same pipeline writes a one-page pre-match brief in
Markdown — copy it, print it, or paste it into the team channel.

**4. Live draft win probability with a reason.**
Every pick updates the probability and shows the contribution breakdown
(champion strength, composition, matchups, draft breadth, side) so a coach can
see *why* the number moved. The model's coefficients ship in the repository.

## How we built it

- **Python pipeline** (`draftdesk/`): telemetry schema + validation, fearless
  rules over historical series, tendency analytics, the ban-value counterfactual,
  the win-probability model, and the brief generator. No third-party runtime
  dependencies.
- **Static app** (`web/`): plain HTML/CSS/ES modules, no build step. The draft
  state machine and model inference are re-implemented in JavaScript and pinned to
  the Python expectations by two test suites.
- **Data**: a seeded synthetic dataset (120 champions, 6 teams, 150 games, 8
  series per opponent) generated from a hidden ground-truth strength model. GRID
  telemetry maps onto the same schema and the pipeline retrains on it with
  `python -m draftdesk.cli build`.
- **Verification**: 37 pytest tests, 17 node engine tests, the same 17 in the
  browser at `/tests/`, and a Playwright end-to-end run that plays a complete
  20-step draft, commits a game and checks the pool shrank.

## JetBrains tools

**PyCharm** — the Python side of DraftDesk is a PyCharm project:

- project interpreter + virtualenv for the pipeline dependencies
  (`.idea/` project configuration is committed as supporting evidence),
- the pytest run configuration: the 37-test suite runs green inside the IDE
  (`pyproject.toml` → `[tool.pytest.ini_options]`),
- inspections and refactoring across `draftdesk/` (unused imports, type hints,
  dictionary access, dead helpers),
- running the analytics from the IDE: `draftdesk.cli build` writes `web/data/`,
  which the app reads.

## Challenges

- **Fearless is a series-level rule, not a game-level one.** Every number had to
  be defined relative to the fearless position (game 1 vs 3+), otherwise a
  champion the opponent only opens with distorts the game-4 model.
- **A ban that doesn't move the board is worth nothing.** The first ranking gave
  +0.0% for most champions because it scored champion strength instead of draft
  change. The method was rebuilt around "which of their five picks does this
  remove, and what replaces it".
- **Two implementations, one definition.** Python for the data work, JavaScript
  for the board, with the same features, tables and coefficients — kept honest by
  writing the same expectations in both test suites.

## What's next

- Plug real GRID telemetry and retrain (no code change).
- Live draft mode from the GRID feed during scrims; per-player comfort updates
  after each series.
- Chance-of-winning-the-series from per-game probabilities instead of per-game
  averages.
