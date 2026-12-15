"""Command line entry point.

    python -m draftdesk.cli build  --data data/sample-scouting.json --out web/data
    python -m draftdesk.cli brief  --data data/sample-scouting.json --opponent vanguard
    python -m draftdesk.cli report --data data/sample-scouting.json --opponent ashfall
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import brief, dataset, model, simulate, tendencies


def _teams(data: dataset.Dataset) -> tuple[str, list[str]]:
    ids = dataset.team_ids(data)
    ours = next((t for t in ids if t == "c9"), ids[0])
    return ours, [t for t in ids if t != ours]


def build(args: argparse.Namespace) -> None:
    data = dataset.load(args.data)
    out = Path(args.out)
    (out / "briefs").mkdir(parents=True, exist_ok=True)

    ours, opponents = _teams(data)
    fitted, metrics = model.train(data)

    analysis = {
        "meta": data.meta,
        "model": fitted.to_dict(),
        "ourTeam": ours,
        "teams": {},
        "opponents": {},
        "pool": [{"id": c["id"], "name": c["name"], "role": c["role"],
                  "archetype": c["archetype"], "power": c["power"]}
                 for c in data.champions.values()],
        "comfort": data.comfort,
    }
    for team in [ours, *opponents]:
        analysis["teams"][team] = tendencies.opponent_report(data, team)

    for opponent in opponents:
        bans = simulate.rank_bans(data, fitted, ours, opponent, game_index=1)
        bans_g3 = simulate.rank_bans(data, fitted, ours, opponent, game_index=3)
        analysis["opponents"][opponent] = {"banRankGame1": bans, "banRankGame3": bans_g3}
        text = brief.render(data, opponent, bans)
        (out / "briefs" / f"{opponent}.md").write_text(text, encoding="utf-8")

    (out / "analysis.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "model.json").write_text(json.dumps(fitted.to_dict(), indent=1), encoding="utf-8")
    (out / "dataset.json").write_text(json.dumps({
        "meta": data.meta,
        "champions": list(data.champions.values()),
        "players": data.players,
        "comfort": data.comfort,
        "games": data.games,
    }, ensure_ascii=False), encoding="utf-8")

    print(f"teams: {ours} vs {', '.join(opponents)}")
    print(f"model: {metrics['holdout']}")
    print(f"artifacts written to {out}")


def brief_cmd(args: argparse.Namespace) -> None:
    data = dataset.load(args.data)
    ours, _ = _teams(data)
    fitted = model.train(data)[0]
    bans = simulate.rank_bans(data, fitted, ours, args.opponent)
    print(brief.render(data, args.opponent, bans))


def report_cmd(args: argparse.Namespace) -> None:
    data = dataset.load(args.data)
    report = tendencies.opponent_report(data, args.opponent)
    print(json.dumps(report, ensure_ascii=False, indent=1))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="draftdesk")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="train the model and write web artifacts")
    p_build.add_argument("--data", default="data/sample-scouting.json")
    p_build.add_argument("--out", default="web/data")
    p_build.set_defaults(func=build)

    p_brief = sub.add_parser("brief", help="print a pre-match brief")
    p_brief.add_argument("--data", default="data/sample-scouting.json")
    p_brief.add_argument("--opponent", required=True)
    p_brief.set_defaults(func=brief_cmd)

    p_report = sub.add_parser("report", help="print the scouting report as JSON")
    p_report.add_argument("--data", default="data/sample-scouting.json")
    p_report.add_argument("--opponent", required=True)
    p_report.set_defaults(func=report_cmd)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
