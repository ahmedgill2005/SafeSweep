# Specification

**Problem.** Recover disk space in a project folder without losing work that cannot be rebuilt.

**Input.** One folder, a profile (cautious, balanced, aggressive), an optional space target in MB, an optional rebuild time limit, and items the user wants to keep.

**Output.** A ranked plan with reasons, a quarantine folder, a restore record and an event log.

## Constraints

1. Only items with status ELIGIBLE and enough belief can be selected.
2. Total rebuild time stays under the limit.
3. The number of active projects that lose their packages stays under the limit.
4. At least one copy of every duplicated file stays.
5. The space target is met. If that is impossible, the agent says so and gives the best safe plan.
6. No file is moved without approval of that exact plan.

## Acceptance tests

| Requirement | Test |
|---|---|
| Correct status for safe and unsafe folders | `tests/test_scanner.py` |
| Hazards always override recovery rules | `tests/test_rules.py` |
| The planner gives the same result as brute force | `tests/test_planner.py` |
| Restore gives back identical content | `tests/test_workflow.py` |
| Unsafe requests are refused | `tests/test_attacks.py` |
| MCP tools cannot move files; dashboard workflow works | `tests/test_interfaces.py` |
