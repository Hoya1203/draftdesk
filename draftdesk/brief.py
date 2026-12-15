"""Pre-match brief generation (Markdown).

Coaches read a brief, not a dashboard. This turns the analytics into one page
they can print or paste into a team channel before a series.
"""
from __future__ import annotations

from .dataset import Dataset
from .tendencies import champion_table, first_rotation, pool_pressure, side_and_macro, team_summary


def _table(headers: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(out)


def render(data: Dataset, team_id: str, bans: list[dict] | None = None) -> str:
    summary = team_summary(data, team_id)
    champions = champion_table(data, team_id)
    rotation = first_rotation(data, team_id)
    pressure = pool_pressure(data, team_id)
    macro = side_and_macro(data, team_id)
    name = summary["teamName"]

    lines = [
        f"# Pre-match brief — {name}",
        "",
        f"**Sample:** {summary['games']} games · {summary['series']} series · patches "
        f"{', '.join(summary['patches'])} · last game {summary['lastGame']}. "
        f"Record {summary['wins']}–{summary['games'] - summary['wins']} ({summary['winRate']}%).",
        "",
        "## 1. What they open with",
        "",
        "Their first rotation is the most scripted part of a draft — it is where a ban lands hardest.",
        "",
    ]
    if rotation:
        lines.append(_table(
            ["Champion", "Role", "Times first-rotation", "Share of games"],
            [[f"**{r['name']}**", r["role"], r["count"], f"{r['share']}%"] for r in rotation[:6]],
        ))
    lines += ["", "## 2. Their pool when fearless rules bite", ""]
    rows = []
    for bucket in ("G1", "G2", "G3+"):
        if bucket in pressure:
            p = pressure[bucket]
            top = ", ".join(t["name"] for t in p["topChampions"][:3])
            rows.append([bucket, p["games"], f"{p['winRate']}%", p["uniqueChampions"],
                         f"{p['avgComfort']:.2f}", top])
    lines.append(_table(["Fearless position", "Games", "Win rate", "Unique champions",
                         "Avg. player comfort", "Most picked"], rows))
    g1 = pressure.get("G1", {}).get("avgComfort")
    late = pressure.get("G3+", {}).get("avgComfort")
    if g1 and late:
        drop = round((late - g1) * 100, 1)
        lines += [
            "",
            f"Average player comfort on their own picks moves from **{g1:.2f} in G1** to "
            f"**{late:.2f} in G3+** ({drop:+.1f} points). That gap is the fearless tax: by game 3 "
            "they are playing champions they did not choose first, which is exactly the game to "
            "make the draft long and uncomfortable.",
        ]
    lines += [
        "",
        "## 3. Bans that actually cost them",
        "",
    ]
    if bans:
        lines.append(_table(
            ["Ban", "Role", "Series swing", "Game 1 swing", "They pivot to", "Evidence (games analyzed)"],
            [[f"**{b['name']}**", b["role"], f"{b['series']['seriesDeltaPct']:+.1f}%", f"{b['deltaPct']:+.1f}%",
              (f"{b['replacement']['name']} ({b['replacement']['comfortDelta']:+.0f} comfort)"
               if b.get("replacement") else "—"),
              f"{b['evidence']['gamesAnalyzed']} games · {b['evidence']['picks']} picks · "
              f"{b['evidence']['bansByOpponents']} bans"]
             for b in bans[:5]],
        ))
        lines.append("")
        lines.append("_Expected change rebuilds their most likely draft with this champion removed and "
                     "scores both drafts with the DraftDesk model (see METHODOLOGY.md). A negative number "
                     "means the ban helps them — their replacement fits better than the champion you banned._")
    else:
        lines.append("_Not enough data yet._")
    lines += [
        "",
        "## 4. Macro signature",
        "",
        _table(["Side", "Games", "Win rate"], [
            ["Blue", macro["blue"]["games"], f"{macro['blue']['winRate']}%"],
            ["Red", macro["red"]["games"], f"{macro['red']['winRate']}%"],
        ]),
        "",
        f"- First blood {macro['firstBloodPct']}% · first dragon {macro['firstDragonPct']}%.",
        f"- Average game length {macro['avgLengthMin']} min "
        f"(G1–G2 {macro['avgLengthEarlySeries']} min, G3+ {macro['avgLengthLateSeries']} min).",
        "",
        "## 5. Draft plan",
        "",
    ]
    if bans:
        primary = bans[0]
        pivot = (f" and they fall back to {primary['replacement']['name']} "
                 f"({primary['replacement']['comfortDelta']:+.0f} comfort)" if primary.get("replacement") else "")
        lines.append(f"1. **Ban {primary['name']} in game 1.** Worth {primary['series']['seriesDeltaPct']:+.1f}% "
                     f"across a Bo3 (fearless keeps it out for the whole series), "
                     f"{primary['deltaPct']:+.1f}% in game 1 alone, on a "
                     f"{primary['evidence']['picks']}-pick sample{pivot}.")
        if len(bans) > 1:
            second = bans[1]
            lines.append(f"2. **Second ban: {second['name']}** ({second['deltaPct']:+.1f}%), or hold it "
                         "for their G2 answer if they flex it.")
        lines.append("3. **Stretch in game 3+.** Their unique-champion count drops in later games; keep two "
                     "comfort picks in reserve for our own game 4.")
    lines += [
        "",
        "---",
        f"Generated by DraftDesk from {summary['games']} games of telemetry. "
        f"Dataset: {'synthetic sample' if data.meta.get('synthetic') else 'connected telemetry'}.",
    ]
    return "\n".join(lines).strip() + "\n"
