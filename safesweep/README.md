# SafeSweep: Safe Local Workspace Recovery Agent

Semester project (CCP option A02), Introduction to Artificial Intelligence, 5th semester, UMT School of Artificial Intelligence.

SafeSweep scans one folder you choose, finds files that can be rebuilt, explains what is safe to remove, and moves only the items you approve into a quarantine. Everything in quarantine can be restored.

![Plan screen](docs/assets/plan.png)

## Problem

Project folders fill up with `node_modules`, virtual environments, build output, caches, old logs and duplicate downloads. Deleting by folder name is risky. A `dist` folder may be the only copy of a release, a `venv` may have no `requirements.txt`, and a `build` folder may contain someone's thesis.

## Features

- Finds seven kinds of artifacts, including virtual environments with unusual names
- Decides with logic rules, Bayesian belief, expected utility and constraint search
- Shows the reason for every decision
- Never moves a file without approval; a dry run is the default in the CLI
- Checks every item again just before moving it
- Restores items and verifies them with SHA-256
- Works through a CLI, a web dashboard and a read-only MCP server
- Runs offline and needs no API key

## AI concepts

| Course topic | Where | Role |
|---|---|---|
| Agents and PEAS | `safesweep/agent.py` | Perceive, reason, plan, ask, act, replan |
| Logic and knowledge representation | `safesweep/rules.py` | 18 rules with forward chaining and a proof trace |
| Probabilistic reasoning | `safesweep/belief.py` | Bayesian update from four kinds of evidence |
| Rational decisions | `safesweep/utility.py` | Expected utility of moving an item |
| Constraint satisfaction | `safesweep/planner.py` | Backtracking with branch-and-bound |

Details are in [docs/COURSE_MAPPING.md](docs/COURSE_MAPPING.md).

## Results

40 random test workspaces with known answers:

| Method | Precision | Recall | F1 | Unsafe items |
|---|---|---|---|---|
| Name-based cleaner (baseline) | 0.428 | 0.918 | 0.584 | 298 |
| Logic only | 0.769 | 1.000 | 0.869 | 73 |
| Bayes only | 0.501 | 0.930 | 0.651 | 225 |
| **SafeSweep** | **0.897** | **0.930** | **0.913** | **26** |

All 19 unsafe requests in the attack test were refused. All 26 remaining mistakes are one scenario: a generated folder with a file edited by hand. The test workspaces are synthetic. See [evaluation/results/RESULTS.md](evaluation/results/RESULTS.md).

## Technology

Python 3.11+, psutil, SQLite, Git, Rich, Streamlit, Model Context Protocol (MCP), pytest, GitHub Actions.

## Installation

Python 3.11 or newer and Git are needed.

**Easiest way on Windows:** unzip the project and double-click `SafeSweep.bat`. The first start installs everything and needs internet. After that SafeSweep opens in its own window.

Manual setup:

Windows:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Linux or macOS:

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

Dashboard:

```
streamlit run app.py
```

Press **Create demo workspace**, then **Scan and plan**.

Command line:

```
python -m evaluation.seed demo_workspace
python -m safesweep -w demo_workspace scan
python -m safesweep -w demo_workspace run
python -m safesweep -w demo_workspace restore --all
```

| Command | Purpose |
|---|---|
| `scan` | List artifacts and their status |
| `plan --profile balanced --target 100 --minutes 20` | Propose a plan |
| `explain payments/dist` | Show rules, belief and utility for one item |
| `compare --minutes 5` | Compare profiles and the greedy planner |
| `approve PLAN` | Approve a plan |
| `execute PLAN` | Dry run; add `--apply` to move files |
| `run` | Plan, reject items, replan, approve and execute in one session |
| `quarantine`, `restore`, `purge --confirm PURGE` | Manage quarantined items |
| `history`, `peas` | Event log and agent description |

Quarantine is on the same disk, so space is freed only after `purge`. Purge is permanent.

## Tests and evaluation

```
python -m pytest
python -m evaluation.run_eval
```

## MCP server

Set `SAFESWEEP_WORKSPACE` to a folder and start `python -m safesweep.mcp_server` from an MCP client. It has four tools: `scan_workspace`, `propose_plan`, `explain_item` and `list_quarantine`. None of them can approve or move files.

## Structure

```
safesweep/     agent, rules, belief, utility, planner, scanner, executor, CLI, MCP server
SafeSweep.bat  double-click to start on Windows
launcher.py    starts the dashboard and opens its window
app.py         dashboard
assets/        dashboard styles
static/        heading font (Archivo Black, open licence)
evaluation/    workspace seeder, baselines, attack test, results
tests/         automated tests
samples/       sample output
docs/          specification, architecture, course mapping
```

Other documents: [FLOW](FLOW.md), [DECISIONS](DECISIONS.md), [AI_USAGE](AI_USAGE.md), [CONTRIBUTING](CONTRIBUTING.md), [REFLECTION](REFLECTION.md), [AGENTS](AGENTS.md).
