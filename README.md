# DraftDesk

**A fearless-draft war room for League of Legends coaches.**

DraftDesk turns match telemetry into three things a coach actually uses before a
series:

1. **A draft board that knows the fearless rules** — 10 bans and 10 picks in the
   professional order, with champions consumed by earlier games of the series
   locked out automatically (hard and soft fearless).
2. **Ban value priced across the whole series** — not "who is strong", but "what
   does removing this champion do to their draft in game 1, 2 and 3", with the
   evidence (games, picks, bans, comfort) attached to every number.
3. **A one-page pre-match brief** generated from the same data — openers, pool
   under pressure, bans that cost them, macro signature and a draft plan.

Built for **Cloud9 x JetBrains: Sky's The Limit Hackathon 2026**, category 2
(LoL macro scouting & draft management).

![Draft board](docs/screens/board.png)

| Scouting | Pre-match brief |
| --- | --- |
| ![Scouting](docs/screens/scouting.png) | ![Brief](docs/screens/brief.png) |

---

## Quickstart

```bash
python -m pip install -r requirements.txt

# 1. regenerate artifacts the app renders (tendencies, model, briefs)
python -m draftdesk.cli build --data data/sample-scouting.json --out web/data

# 2. serve the app
python -m http.server 8000 --directory web
# open http://localhost:8000
```

The repository ships the built artifacts in `web/data/`, so step 1 is only
needed after changing the data or the pipeline.

## Tests

```bash
python -m pytest -q                 # 37 tests: dataset, fearless rules, analytics, model, brief, CLI
node --test web/tests/engine.test.mjs  # 17 tests: the browser engine (same rules, shipped code)
python tools/e2e_check.py           # real browser: plays a full draft, commits a game, renders brief
```

The same engine suite also runs in the browser at `web/tests/index.html`, so a
judge can verify the shipped build without installing anything.

## What it answers

| Coaching question | Where DraftDesk answers it |
| --- | --- |
| What do they open with? | Scouting → *First rotation* (share of games) |
| How does their draft change in fearless game 3/4/5? | Scouting → *Pool under fearless pressure* (comfort per fearless position) |
| Which ban actually hurts them? | Draft board → *Ban value* (series swing, game-1 swing, their pivot) |
| What happens to our odds if we take this champion? | *Win probability* gauge + contribution breakdown, updated per pick |
| What do I take into the series? | *Pre-match brief* (Markdown, copy or print) |

## Architecture

```
data/sample-scouting.json      telemetry (synthetic sample; GRID can be mapped onto it)
tools/gen_sample_data.py       generates the sample dataset (seeded, reproducible)
tools/train_model.py           optional standalone training run
draftdesk/                     Python pipeline
  dataset.py                   schema validation + lookups
  fearless.py                  fearless locking, pool timeline, series legality
  tendencies.py                pick/ban tables, first rotation, pool pressure, macro
  simulate.py                  likely draft, ban value, series pricing
  model.py                     five-feature logistic win-probability model
  brief.py                     Markdown pre-match brief
  cli.py                       `build`, `brief`, `report`
tests/test_draftdesk.py        pytest suite
web/                           the app (static, no build step)
  index.html, css/, js/app.js  UI
  js/engine.js                 draft state machine + win model (mirrors the pipeline)
  data/                        built artifacts (analysis.json, model.json, briefs/)
  tests/index.html             in-browser engine suite
```

**Why two languages.** The analytics and the model are trained and tested in
Python (that is where the data work belongs, and where a coach's analyst can
extend it). The board has to run instantly in a browser at a desk during
draft prep, so the state machine and the model *inference* are re-implemented in
plain JavaScript — same features, same tables, same coefficients, pinned by two
test suites.

## Data

The bundled dataset is **synthetic** (`meta.synthetic = true`): 120 champions,
6 teams, 150 games across 8 series per opponent, generated with
`tools/gen_sample_data.py` from a hidden ground-truth strength model plus noise.
It exists so the pipeline, the app and the tests are fully reproducible without
redistributing anyone's telemetry.

To run on real data, map GRID telemetry to the schema in
[`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) and rerun `python -m draftdesk.cli build`.
No code changes needed.

## Limits (said out loud)

- The model is deliberately small and interpretable, not a black box: five
  features, logistic link, weights printed in `web/data/model.json`.
- Ban value is a counterfactual over *their most likely draft*, not a
  simulation of every possible response. It states the assumption.
- Confidence labels are sample-size based (`n < 8` = low). A number with `n = 3`
  is shown as a number with `n = 3`, never hidden.
- Champion and team names appear as data only; no Riot artwork, logos or
  trademarks are used anywhere in the project or the demo.

## License

MIT — see [LICENSE](LICENSE).
