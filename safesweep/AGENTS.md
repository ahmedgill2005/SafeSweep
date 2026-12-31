# Instructions for AI coding agents

## Project

SafeSweep recommends rebuildable files, asks for approval and moves them to quarantine. Read `FLOW.md` and `DECISIONS.md` first.

## Structure

- `safesweep/`: core package. Module roles are in `docs/ARCHITECTURE.md`.
- `app.py`: dashboard. No decision logic here.
- `evaluation/`: seeder, baselines, attacks, results.
- `tests/`: pytest.

## Rules that must not be broken

1. Only `executor.py` may move or delete user files.
2. No move without an approved plan with a matching hash.
3. A BLOCKED item can never be selected, whatever its belief or utility.
4. Never follow symbolic links.
5. MCP tools must not approve, execute, restore or purge.
6. Fail safe: if something cannot be read, use REVIEW or refuse.
7. Never test on real user folders. Use `python -m evaluation.seed`.

## Conventions

- Python 3.11+, standard library first, short functions, clear names.
- Paths are stored relative to the workspace with `/`.
- Open text files with `encoding="utf-8"`.
- A new hazard needs a fact in `scanner.py`, a rule in `rules.py` and a test.
- A new constraint goes in `violates` in `planner.py` and in `brute_force` in the test.

## Before finishing

```
python -m pytest
python -m evaluation.run_eval
```

If results change, update the tables in `README.md`. Do not edit result files by hand.
