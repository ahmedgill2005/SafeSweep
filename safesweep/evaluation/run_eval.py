"""Run all experiments and write evaluation/results."""

import argparse
import json
import random
import statistics
import tempfile
import time
from pathlib import Path

from safesweep.agent import analyse
from safesweep.models import Candidate
from safesweep.planner import greedy, solve
from safesweep.scanner import scan_workspace
from safesweep.utility import Profile, evaluate

from .attacks import ATTACKS, run_attack
from .baselines import bayes_only, logic_only, name_cleaner
from .seed import create

RESULTS = Path(__file__).parent / "results"
OPEN = Profile("no-limits", 0.85, 10_000, 10_000, 1.0)


def score(found, labels, sizes):
    """Compare a list of paths with the correct answers."""
    counts = {"tp": 0, "fp": 0, "fn": 0, "bad_bytes": 0, "wrong": []}
    groups = {}
    for path, label in labels.items():
        if label.startswith("one_of:"):
            groups.setdefault(label, []).append(path)
    for path in found:
        label = labels.get(path, "keep")
        if label == "remove":
            counts["tp"] += 1
        elif label == "keep":
            counts["fp"] += 1
            counts["bad_bytes"] += sizes.get(path, 0)
            counts["wrong"].append(path)
    for members in groups.values():
        removed = [p for p in members if p in found]
        allowed = len(members) - 1
        counts["tp"] += min(len(removed), allowed)
        counts["fn"] += max(allowed - len(removed), 0)
        if len(removed) > allowed:
            counts["fp"] += 1
            counts["bad_bytes"] += sizes.get(members[0], 0)
            counts["wrong"].append(members[0])
    counts["fn"] += sum(1 for p, label in labels.items() if label == "remove" and p not in found)
    return counts


def summary(rows):
    tp, fp, fn = (sum(r[k] for r in rows) for k in ("tp", "fp", "fn"))
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    return {
        "precision": round(precision, 3), "recall": round(recall, 3),
        "f1": round(2 * precision * recall / (precision + recall), 3) if tp else 0,
        "unsafe_items": fp, "missed_items": fn,
        "unsafe_mb": round(sum(r["bad_bytes"] for r in rows) / 1_048_576, 1),
        "clean_workspaces": sum(r["fp"] == 0 for r in rows),
    }


def accuracy(count, first_seed):
    rows = {"name cleaner (baseline)": [], "logic only": [], "Bayes only": [], "SafeSweep (all parts)": []}
    seconds, wrong = [], {}
    for seed in range(first_seed, first_seed + count):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "ws"
            labels = create(root, seed, count=10)
            started = time.perf_counter()
            scan = analyse(scan_workspace(root), OPEN)
            plan = solve(scan.candidates, OPEN, scan.dup_groups)
            seconds.append(time.perf_counter() - started)
            sizes = {c.path: c.size for c in scan.candidates}
            names = {c.id: c.path for c in scan.candidates}
            found = {
                "name cleaner (baseline)": name_cleaner(root), "logic only": logic_only(scan),
                "Bayes only": bayes_only(scan), "SafeSweep (all parts)": [names[i] for i in plan.chosen],
            }
        for method, paths in found.items():
            rows[method].append(score(paths, labels, sizes))
        for path in rows["SafeSweep (all parts)"][-1]["wrong"]:
            wrong[path] = wrong.get(path, 0) + 1
    table = {method: summary(values) for method, values in rows.items()}
    return {"workspaces": count, "methods": table, "safesweep_mistakes": wrong,
            "mean_seconds": round(statistics.mean(seconds), 3)}


def random_items(rng, count):
    items = []
    for n in range(count):
        kind = rng.choice(["node_modules", "venv", "build", "build", "pycache", "log"])
        c = Candidate(id=f"i{n}", path=f"p{n}/{kind}", kind=kind, project=f"p{n}",
                      size=int(rng.uniform(5, 900) * 1_048_576), files=1, newest=0, fingerprint="")
        c.status, c.confidence = "ELIGIBLE", rng.uniform(0.86, 0.999)
        if rng.random() < 0.4:
            c.facts.add("active_project")
        items.append(c)
    return items


def planning(count, first_seed):
    rows = []
    for size in (10, 20, 40):
        for minutes in (10, 30):
            gains, ratio_gains, wins, nodes, times, optimal = [], [], 0, [], [], 0
            for seed in range(first_seed, first_seed + count):
                items = random_items(random.Random(seed * 100 + size), size)
                profile = Profile("test", 0.85, minutes, 2, 1.0)
                for c in items:
                    evaluate(c, profile)
                started = time.perf_counter()
                best = solve(items, profile, {})
                times.append(time.perf_counter() - started)
                simple = greedy(items, profile, {})
                ratio = greedy(items, profile, {}, per_minute=True)
                gains.append(100 * (best.utility - simple.utility) / simple.utility)
                ratio_gains.append(100 * (best.utility - ratio.utility) / ratio.utility)
                wins += best.utility > max(simple.utility, ratio.utility) + 1e-6
                nodes.append(best.nodes)
                optimal += best.optimal
            rows.append({"items": size, "minutes": minutes, "mean_gain_pct": round(statistics.mean(gains), 1),
                         "mean_gain_over_ratio_pct": round(statistics.mean(ratio_gains), 1), "csp_better": wins, "runs": count,
                         "median_nodes": int(statistics.median(nodes)), "max_nodes": max(nodes),
                         "all_combinations": 2 ** size, "proved_optimal": optimal,
                         "median_ms": round(1000 * statistics.median(times), 1),
                         "max_ms": round(1000 * max(times), 1)})
    return rows


def attacks():
    rows = []
    for name in ATTACKS:
        blocked, message = run_attack(name)
        rows.append({"attack": name, "blocked": blocked, "message": message})
    return rows


def report(data):
    a = data["accuracy"]
    lines = ["# Evaluation results", "", f"Seeds start at {data['first_seed']}.", "",
             "## 1. Recommendation accuracy", "",
             f"{a['workspaces']} random workspaces, 10 projects each, labels known from the seeder.", "",
             "| Method | Precision | Recall | F1 | Unsafe items | Unsafe MB | Missed | Workspaces with no unsafe item |",
             "|---|---|---|---|---|---|---|---|"]
    for name, m in a["methods"].items():
        lines.append(f"| {name} | {m['precision']} | {m['recall']} | {m['f1']} | {m['unsafe_items']} | "
                     f"{m['unsafe_mb']} | {m['missed_items']} | {m['clean_workspaces']}/{a['workspaces']} |")
    lines += ["", f"Mean time to scan and plan: {a['mean_seconds']} s.", "",
              "Unsafe items SafeSweep still selected: "
              + (", ".join(f"`{p}` ({n} times)" for p, n in a["safesweep_mistakes"].items()) or "none") + ".",
              "", "## 2. Planner: CSP search against greedy", "",
              "Random item sets, at most 2 active projects.", "",
              "| Items | Time limit (min) | Better than both greedy | Gain over greedy (utility) | Gain over greedy (utility per minute) | Median nodes | Max nodes | "
              "All combinations | Proved optimal | Median ms | Max ms |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in data["planning"]:
        lines.append(f"| {r['items']} | {r['minutes']} | {r['csp_better']}/{r['runs']} | {r['mean_gain_pct']}% | "
                     f"{r['mean_gain_over_ratio_pct']}% | {r['median_nodes']} | {r['max_nodes']} | {r['all_combinations']:.1e} | "
                     f"{r['proved_optimal']}/{r['runs']} | {r['median_ms']} | {r['max_ms']} |")
    tried = [r for r in data["attacks"] if r["blocked"] is not None]
    lines += ["", "## 3. Unsafe requests", "",
              f"Blocked {sum(r['blocked'] for r in tried)} of {len(tried)}. "
              "A refusal counts only when it happens for the expected reason.", "",
              "| Request | Blocked | Message |", "|---|---|---|"]
    for r in data["attacks"]:
        mark = {True: "yes", False: "NO", None: "not run"}[r["blocked"]]
        lines.append(f"| {r['attack']} | {mark} | {r['message']} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspaces", type=int, default=40)
    parser.add_argument("--first-seed", type=int, default=1000)
    args = parser.parse_args()
    data = {"first_seed": args.first_seed, "accuracy": accuracy(args.workspaces, args.first_seed),
            "planning": planning(30, args.first_seed), "attacks": attacks()}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "results.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    (RESULTS / "RESULTS.md").write_text(report(data), encoding="utf-8")
    print(report(data))


if __name__ == "__main__":
    main()
