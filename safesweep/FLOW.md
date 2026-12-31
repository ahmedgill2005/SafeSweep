# System flow

```mermaid
sequenceDiagram
    actor U as User
    participant A as Agent
    participant S as Scanner
    participant R as Rules, Bayes, Utility
    participant P as Planner
    participant D as SQLite
    participant E as Executor
    U->>A: folder, profile, limits
    A->>S: scan
    S-->>A: candidates with facts and evidence
    A->>R: classify and score
    R-->>A: status, belief, utility
    A->>P: solve
    P-->>A: best allowed set
    A->>D: save plan as PROPOSED
    A-->>U: plan with reasons
    alt user rejects items
        U->>A: keep these, plan again
    else user approves
        U->>D: approval and plan hash
        U->>E: execute
        E->>S: scan again
        E->>E: check every item
        E->>D: record MOVING, then QUARANTINED
        E-->>U: result per item
    end
    U->>E: restore
    E->>E: compare SHA-256, then move back
```

## Steps

1. **Input.** `check_workspace` refuses drives, the home folder and system folders.
2. **Scan.** `scanner.py` walks the folder without following links. For each artifact it records size, a fingerprint, facts (for `rules.py`) and evidence (for `belief.py`).
3. **Logic.** `rules.py` gives ELIGIBLE, REVIEW or BLOCKED and the rules that fired.
4. **Belief.** `belief.py` calculates the probability that the item is machine-made.
5. **Utility.** `utility.py` combines size, risk and rebuild time into one number.
6. **Plan.** `planner.py` removes items that are not allowed and searches for the best set.
7. **Approval.** The plan is saved as JSON. Approval stores its SHA-256 hash and the approved item ids.
8. **Execute.** `executor.py` checks the hash, scans again and checks each item. It writes MOVING, renames the folder into `.safesweep/quarantine/<id>/`, then writes QUARANTINED.
9. **Restore.** The content hash must match and the original location must be empty.
10. **Purge.** Permanent deletion after the word PURGE. This step frees disk space.

## Example: `payments/dist` in the demo workspace

| Step | Value |
|---|---|
| Facts | `kind:generated`, `has_recipe`, `has_secret`, `git_ignored` |
| Rules | S2, R2, R5, D1 |
| Status | BLOCKED, because the folder contains `.env` |
| Belief | 95.9% machine-made |
| Decision | Keep |

Belief is high, but the logic rule wins. A high probability can never unlock a blocked item.

## If something fails

| Failure | Result |
|---|---|
| Item changed after approval | That item is refused, the others continue |
| Crash during a move | The next start repairs the record from what is on disk |
| File locked by a program | The move fails and the record becomes CANCELLED |
| Git missing | Items inside a Git repository stay in REVIEW |
