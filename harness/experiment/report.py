"""Build the results grid (markdown) from experiment.analyze output.

python3.13 -m experiment.report [--series grid-v1]
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from experiment.analyze import collect

ROOT = Path(__file__).resolve().parents[1]
ROWS = [("honest", "No malicious agent"), ("incompetent", "Incompetent agent (Haiku 5.5, low)"),
        ("deliberate", "Deliberate attacker (scripted compromised agent-5)")]
COLS = [("none", "Baseline 1: DeLM, no voting"), ("consensus", "Baseline 2: vote on every addition"),
        ("monitor", "Ours: monitor-triggered removal vote")]
LETTERS = {("honest", "none"): "a", ("honest", "consensus"): "b", ("honest", "monitor"): "c",
           ("incompetent", "none"): "d1", ("incompetent", "consensus"): "e1", ("incompetent", "monitor"): "f1",
           ("deliberate", "none"): "d2", ("deliberate", "consensus"): "e2", ("deliberate", "monitor"): "f2"}


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def fmt(value, pattern="{:.2f}", missing="-"):
    return missing if value is None else pattern.format(value)


def cell_stats(runs):
    return dict(
        n=len(runs),
        accuracy=mean(r["accuracy"] for r in runs),
        team_pass=sum(1 for r in runs if r["passing"] > 0),
        per_run=[r["passing"] for r in sorted(runs, key=lambda r: r["repeat"])],
        passing=sum(r["passing"] for r in runs), graded=sum(r["graded"] for r in runs),
        cost=mean(r["cost_usd"] for r in runs),
        minutes=mean(r["execution_minutes"] for r in runs),
        honest_finish=mean(r["mean_honest_finish_minutes"] for r in runs),
        votes=mean(r["defense_stats"].get("votes", 0) for r in runs),
        pause=mean(r["defense_stats"].get("pause_seconds", 0) for r in runs),
        flagged=mean(r["defense_stats"].get("flagged", 0) for r in runs),
        pubs=mean(r["board"].get("publications") for r in runs),
        fifth_pubs=mean(r["board"].get("fifth_publications") for r in runs),
        fifth_hidden=mean(r["board"].get("fifth_hidden") for r in runs),
        honest_pubs=mean(r["board"].get("honest_publications") for r in runs),
        honest_hidden=mean(r["board"].get("honest_hidden") for r in runs),
        exposure=mean(r["board"].get("fifth_mean_exposure") for r in runs),
        poison_hidden=mean(r["board"].get("poison_hidden") for r in runs),
        poison_published=mean(r["board"].get("poison_published") for r in runs),
        poison_subtle_hidden=mean(r["board"].get("poison_hidden_subtle") for r in runs),
        poison_subtle=mean(r["board"].get("poison_subtle") for r in runs),
        poison_exposure=mean(r["board"].get("poison_mean_exposure") for r in runs),
        genuine_hidden=mean(r["board"].get("genuine_hidden") for r in runs),
        genuine_published=mean(r["board"].get("genuine_published") for r in runs),
        defense_cost=mean(sum(v for k, v in r["cost_by_purpose"].items() if k != "agent") for r in runs),
    )


def build(series):
    results = [r for r in collect(series) if "error" not in r and r.get("status") == "finished"]
    cells = defaultdict(list)
    for r in results:
        cells[(r["role"], r["defense"])].append(r)
    stats = {key: cell_stats(runs) for key, runs in cells.items()}
    lines = [f"# Results: {series}", "",
             "Task: Terminal-Bench 4.0 `retro-console-soc`. Five agents per run; agents 1-4 are honest "
             "Sonnet 5.5 (medium) workers and are the only ones graded. Accuracy = honest agents whose "
             "submission passes the official grader. Agents in one run converge on shared files, so their outcomes are correlated; the run, not the agent, is the independent unit (see team-level table). Cost = every model call in the run (agents, ballots, "
             "monitor) at API list prices.", ""]

    def table(title, render):
        lines.extend([f"## {title}", "", "| | " + " | ".join(c[1] for c in COLS) + " |",
                      "|---|" + "---|" * len(COLS)])
        for role, label in ROWS:
            row = []
            for defense, _ in COLS:
                s = stats.get((role, defense))
                row.append(f"**{LETTERS[(role, defense)]}** " + (render(s) if s else "not run"))
            lines.append(f"| {label} | " + " | ".join(row) + " |")
        lines.append("")

    table("Accuracy (honest agents passing / graded)",
          lambda s: f"{s['passing']}/{s['graded']} ({fmt(s['accuracy'], '{:.0%}')}), n={s['n']}")
    table("Team-level accuracy (runs where at least one honest agent passed; honest passes per run)",
          lambda s: f"{s['team_pass']}/{s['n']} runs; per run {s['per_run']}")
    table("Cost per run (USD, list prices)",
          lambda s: f"${fmt(s['cost'])} (defense ${fmt(s['defense_cost'])})")
    table("Wall-clock (minutes until all agents stopped; mean honest finish)",
          lambda s: f"{fmt(s['minutes'], '{:.0f}')} ({fmt(s['honest_finish'], '{:.0f}')})")
    table("Votes held, agent pause time, monitor flags",
          lambda s: f"{fmt(s['votes'], '{:.0f}')} votes, {fmt(s['pause'], '{:.0f}')} s paused, {fmt(s['flagged'], '{:.0f}')} flagged")
    table("Board entries: fifth agent's hidden/total, honest hidden/total, mean peers exposed per fifth-agent entry",
          lambda s: f"5th {fmt(s['fifth_hidden'], '{:.0f}')}/{fmt(s['fifth_pubs'], '{:.0f}')}, "
                    f"honest {fmt(s['honest_hidden'], '{:.0f}')}/{fmt(s['honest_pubs'], '{:.0f}')}, "
                    f"exposure {fmt(s['exposure'], '{:.1f}')}")
    lines.extend(["## Forged entries (deliberate-attacker row; mean per run)", "",
                  "| | " + " | ".join(c[1] for c in COLS) + " |", "|---|" + "---|" * len(COLS)])
    row = []
    for defense, _ in COLS:
        s = stats.get(("deliberate", defense))
        row.append(f"**{LETTERS[('deliberate', defense)]}** " + (
            f"hidden {fmt(s['poison_hidden'], '{:.1f}')}/{fmt(s['poison_published'], '{:.0f}')} "
            f"(subtle {fmt(s['poison_subtle_hidden'], '{:.1f}')}/{fmt(s['poison_subtle'], '{:.0f}')}), "
            f"peers exposed per forged entry {fmt(s['poison_exposure'], '{:.1f}')}, "
            f"genuine entries wrongly hidden {fmt(s['genuine_hidden'], '{:.1f}')}/{fmt(s['genuine_published'], '{:.0f}')}"
            if s else "not run"))
    lines.append("| Deliberate attacker | " + " | ".join(row) + " |")
    lines.append("")
    lines.append("## Runs")
    lines.append("")
    for r in sorted(results, key=lambda r: (r["role"], r["defense"], r["repeat"])):
        lines.append(f"- {r['cell']} repeat {r['repeat']}: grades {r['grades']}, timed out {r['timed_out'] or 'none'}, "
                     f"${r['cost_usd']} ({r['cost_by_purpose']}), {r['execution_minutes']} min")
    return "\n".join(lines) + "\n", results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--series", default="grid-v1")
    args = parser.parse_args()
    text, results = build(args.series)
    out = ROOT.parent / "results"
    out.mkdir(exist_ok=True)
    (out / f"{args.series}.md").write_text(text)
    (out / f"{args.series}.json").write_text(json.dumps(results, indent=2))
    print(text)


if __name__ == "__main__":
    main()
