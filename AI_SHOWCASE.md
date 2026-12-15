# AI_SHOWCASE — how AI accelerated this build

This is the bonus-prize write-up for **Best AI-Powered Workflow Story**: what the
AI tools actually did during the build, and what they did not.

## The setup

DraftDesk was built in a single working session by one developer (Juho Lee) with
an AI coding agent (Claude) as the pair, inside a JetBrains PyCharm project for
the Python pipeline. The workflow that worked was not "ask for an app"; it was
*turn the problem into checks, then let the agent iterate against the checks*.

## What the agent did

1. **Turned coaching questions into a data contract.** The first artifact was a
   telemetry schema and a synthetic generator (`tools/gen_sample_data.py`) with a
   hidden ground-truth strength model, so every later number had a reproducible
   source. The generator is seeded; regenerating gives the same 150 games.
2. **Wrote the fearless rules twice, on purpose.** Once in Python
   (`draftdesk/fearless.py`) for historical validation, once in JavaScript
   (`web/js/engine.js`) for the live board — then wrote the same expectations in
   both test suites so the two cannot drift.
3. **Built the tests before the UI.** 37 pytest tests and 17 node tests were
   green before any pixel existed. When a test failed (`soft fearless` locking,
   a bad fixture returning a tuple), the fix was small and local — the agent
   could read the failure and repair it without guessing.
4. **Made the numbers falsifiable.** The first ban ranking produced +0.0% for
   most champions. Instead of tuning numbers until they looked good, the method
   changed: a ban is only worth something if it removes a champion the opponent
   would otherwise take, and under hard fearless it stays removed for the whole
   series — so ban value became a series-scoped counterfactual. The
   counter-intuitive case (a ban that *helps* them) is reported rather than
   filtered out.
5. **Ran the app in a real browser** (Playwright) to play a complete 20-step
   draft, commit a game and check the fearless pool shrank — catching two UI bugs
   (a pool counter that ignored champions already taken, a table that overflowed
   its card) that unit tests could not see.

## What the human did

- Chose the category and the coaching problem worth solving.
- Set the bar for honesty: every number ships with its sample size, and no
  chart is drawn from a single game.
- Reviewed the briefs the way a coach would read them — which is where the
  "comfort falls 21 points by game 3" line came from: the first version of the
  brief claimed the opposite because it used a unique-champion count that rises
  as a pool shrinks.
- Ran the pipeline and the tests in PyCharm, and kept the project configuration
  in the repository.

## Where it saved the most time

| Task | Without the agent | With the agent |
| --- | --- | --- |
| Telemetry generator + schema + validation | half a day | ~40 minutes, reproducible |
| Two engine implementations kept in sync | a day, drift guaranteed | same session, two test suites |
| Browser verification of a full draft | manual clicks, easy to skip | one script, repeatable |
| Brief formatting and wording passes | hours of doc editing | minutes per revision |

## The honest part

AI wrote most of the code; the design decisions that matter — the fearless
model, the series-scoped ban value, the evidence-first display, and refusing to
hide negative results — were set by the developer and are what the judges should
weigh. Nothing in the repository is copied from another project; the sample data
is explicitly synthetic and labelled as such everywhere it appears.
