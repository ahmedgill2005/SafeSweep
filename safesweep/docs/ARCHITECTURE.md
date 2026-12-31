# Architecture

```mermaid
flowchart LR
    U[User] --> UI[CLI or dashboard]
    LLM[MCP client] --> M[MCP server, read-only]
    UI --> A[agent.py]
    M --> A
    A --> S[scanner.py<br/>files, Git, processes]
    S --> R[rules.py<br/>logic]
    S --> B[belief.py<br/>Bayes]
    R --> P[planner.py<br/>CSP search]
    B --> V[utility.py<br/>expected utility]
    V --> P
    P --> D[(SQLite<br/>plans, actions, events)]
    UI -->|approve| D
    D --> E[executor.py<br/>check again, then move]
    E --> Q[(Quarantine)]
    Q -->|restore| W[Workspace]
```

| Module | Responsibility | Changes user files |
|---|---|---|
| `knowledge.py` | Artifact kinds, rebuild commands, hazard names | no |
| `scanner.py` | Turns files, Git status and processes into facts and evidence | no |
| `rules.py` | Derives ELIGIBLE, REVIEW or BLOCKED | no |
| `belief.py` | Probability that the item is machine-made | no |
| `utility.py` | Space value minus risk and rebuild cost | no |
| `planner.py` | Chooses the best allowed set | no |
| `safety.py` | Checks paths and the workspace | no |
| `store.py` | SQLite records in `.safesweep` | no |
| `executor.py` | Quarantine, restore, purge | yes |
| `agent.py` | Connects all steps | no |

`executor.py` is the only module that moves or deletes user files.
