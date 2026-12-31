# Course concept mapping

## 1. Agents and environments (PEAS)

Code: `safesweep/agent.py`

| | |
|---|---|
| Performance | Space recovered, correct recommendations, zero unsafe actions, low rebuild time |
| Environment | One folder: partially observable, dynamic, sequential, discrete |
| Actuators | Propose, quarantine, restore, purge |
| Sensors | Metadata, file names, hashes, Git status, running processes |

It is a utility-based agent. When the user rejects an item, it plans again without it.

Evidence: `tests/test_workflow.py`

## 2. Logic and knowledge representation

Code: `safesweep/rules.py`

Facts are strings such as `git_tracked`. A rule fires when all its needed facts are known and none of its absent facts are known. The engine repeats until nothing new can be derived. Rules are split into three layers so that "absent" is checked only after that fact can no longer appear.

Example: `kind:dependency + has_recipe => rebuildable => recoverable => ELIGIBLE`

Evidence: `tests/test_rules.py`

## 3. Probabilistic reasoning

Code: `safesweep/belief.py`

Naive Bayes update starting from a prior of 0.5:

`P(A|e) = P(e|A)P(A) / (P(e|A)P(A) + P(e|not A)P(not A))`

| Evidence | P(e given artifact) | P(e given not) |
|---|---|---|
| Specific name such as `node_modules` | 0.85 | 0.10 |
| Manifest or build file next to it | 0.90 | 0.35 |
| Contents look right | 0.90 | 0.10 |
| Ignored by Git | 0.90 | 0.15 |

Unknown evidence is skipped. The numbers were set by hand, not learned.

Evidence: `tests/test_belief_utility.py`

## 4. Rational decisions

Code: `safesweep/utility.py`

`U = 10*log2(1 + MB) - risk_weight*(1 - belief)*harm - rebuild_minutes*(3 if active else 1)`

Keeping an item has utility 0. The profile sets the risk weight.

Evidence: `tests/test_belief_utility.py`

## 5. Constraint satisfaction

Code: `safesweep/planner.py`

- Variables: one per item
- Domain: KEEP or QUARANTINE
- Constraints: status and belief, rebuild time, active projects, last copy, space target
- Search: backtracking with an upper bound from the fractional knapsack problem

Evidence: `tests/test_planner.py` compares 25 random problems with brute force.

## Tools explored beyond class

| Tool | Use | Limitation found |
|---|---|---|
| psutil | Detects folders used by running programs | Cannot read some processes of other users; does not check open files |
| SQLite | Plans, approvals, crash repair | Not protected from a person who edits the database |
| MCP | Lets an LLM client read plans | Version 2 of the library renamed `FastMCP`, so older examples fail |
| Git commands | Tracked and ignored status | Without Git, items inside repositories stay in REVIEW |
