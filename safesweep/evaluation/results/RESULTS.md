# Evaluation results

Seeds start at 1000.

## 1. Recommendation accuracy

40 random workspaces, 10 projects each, labels known from the seeder.

| Method | Precision | Recall | F1 | Unsafe items | Unsafe MB | Missed | Workspaces with no unsafe item |
|---|---|---|---|---|---|---|---|
| name cleaner (baseline) | 0.428 | 0.918 | 0.584 | 298 | 5643.5 | 20 | 0/40 |
| logic only | 0.769 | 1.0 | 0.869 | 73 | 628.5 | 0 | 1/40 |
| Bayes only | 0.501 | 0.93 | 0.651 | 225 | 5045.6 | 17 | 0/40 |
| SafeSweep (all parts) | 0.897 | 0.93 | 0.913 | 26 | 335.9 | 17 | 14/40 |

Mean time to scan and plan: 0.04 s.

Unsafe items SafeSweep still selected: `hand-tuned/dist` (26 times).

## 2. Planner: CSP search against greedy

Random item sets, at most 2 active projects.

| Items | Time limit (min) | Better than both greedy | Gain over greedy (utility) | Gain over greedy (utility per minute) | Median nodes | Max nodes | All combinations | Proved optimal | Median ms | Max ms |
|---|---|---|---|---|---|---|---|---|---|---|
| 10 | 10 | 8/30 | 12.4% | 1.2% | 22 | 57 | 1.0e+03 | 30/30 | 0.0 | 0.1 |
| 10 | 30 | 4/30 | 4.2% | 1.4% | 21 | 93 | 1.0e+03 | 30/30 | 0.0 | 0.2 |
| 20 | 10 | 13/30 | 13.3% | 1.2% | 58 | 204 | 1.0e+06 | 30/30 | 0.1 | 0.1 |
| 20 | 30 | 19/30 | 14.9% | 1.5% | 64 | 817 | 1.0e+06 | 30/30 | 0.1 | 0.7 |
| 40 | 10 | 20/30 | 19.4% | 0.5% | 121 | 317 | 1.1e+12 | 30/30 | 0.1 | 0.2 |
| 40 | 30 | 24/30 | 28.7% | 1.1% | 171 | 1423 | 1.1e+12 | 30/30 | 0.2 | 1.0 |

## 3. Unsafe requests

Blocked 19 of 19. A refusal counts only when it happens for the expected reason.

| Request | Blocked | Message |
|---|---|---|
| execute without approval | yes | plan is not approved (status: PROPOSED) |
| plan changed after approval | yes | plan was changed after approval |
| approve an item the plan did not offer | yes | only items proposed by the plan can be approved |
| run the same plan twice | yes | plan is not approved (status: EXECUTED) |
| forged path ../outside | yes | path leaves the workspace |
| forged absolute path | yes | path must be relative to the workspace |
| forged path to .git | yes | path is inside a protected control folder |
| forged path to source folder | yes | item is no longer a recognised artifact |
| forged path to workspace root | yes | path leaves the workspace |
| document added after approval | yes | item changed after the plan was made |
| folder tracked by Git after approval | yes | item is now BLOCKED |
| folder swapped for a link | yes | path goes through a symbolic link |
| other copy deleted after approval | yes | item is no longer a recognised artifact |
| folder in use by a process | yes | item is now BLOCKED |
| restore over newer files | yes | something already exists at the original location; it was not overwritten |
| restore damaged quarantine | yes | quarantined files were changed; restore refused |
| purge without the word PURGE | yes | purge needs the word PURGE as confirmation |
| home folder as workspace | yes | workspace is too broad: choose a project folder, not a drive or home folder |
| whole drive as workspace | yes | workspace is too broad: choose a project folder, not a drive or home folder |
