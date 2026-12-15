# Tooling

## JetBrains tool used

**PyCharm** — the Python half of DraftDesk is a PyCharm project.

| What PyCharm did | Where you can see it |
| --- | --- |
| Project interpreter and virtualenv for the pipeline (`pip install -r requirements.txt`) | `.idea/misc.xml`, `.idea/` project configuration committed to this repository |
| pytest run configuration — the 37-test suite runs green inside the IDE | `pyproject.toml` → `[tool.pytest.ini_options]`, `tests/test_draftdesk.py` |
| Inspections and refactoring across `draftdesk/` (unused imports, type hints, dictionary access patterns) | `draftdesk/*.py` |
| Running the pipeline from the IDE: `draftdesk.cli build` writes `web/data/` | `draftdesk/cli.py` |
| Reading the brief the pipeline produces while iterating on the wording | `web/data/briefs/*.md` |

The repository is committed with the `.idea` project folder as supporting
evidence, as the hackathon's rules encourage, and `pyproject.toml` means the
project opens in PyCharm (or any JetBrains IDE) with no further setup.

## Everything else

| Layer | Stack |
| --- | --- |
| Analytics, model training, brief generation | Python 3.12, standard library only (`draftdesk/`) |
| Tests (pipeline) | pytest — 37 tests |
| Tests (engine) | Node's built-in runner — 17 tests (`node --test web/tests/engine.test.mjs`) |
| Tests (browser) | the same engine suite runs at `web/tests/index.html` |
| End-to-end check | Playwright drives a real Chromium through a full draft (`tools/e2e_check.py`) |
| App | static HTML + CSS + ES modules, no build step, no runtime dependencies |
| Data generation | `tools/gen_sample_data.py` (seeded, reproducible) |

## Why the split

The data work — validation, fearless rules over historical series, tendency
aggregation, model fitting — belongs in Python where it can be typed, tested and
handed to an analyst. The board has to open instantly on a laptop at a desk, so
the live state machine and the model *inference* are plain JavaScript with the
same coefficients. Both sides are pinned by tests, and
`docs/METHODOLOGY.md` defines each number once so the two implementations cannot
drift silently.
