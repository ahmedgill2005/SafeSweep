# Decisions

| # | Decision | Alternatives | Why | Trade-off |
|---|---|---|---|---|
| 1 | Logic rules decide what is forbidden; probability only decides among allowed items | One combined score | A high score must never unlock a folder with a password file or tracked code | More items stay in REVIEW |
| 2 | Quarantine by renaming inside the workspace | Delete; system recycle bin; copy to another folder | Fast, reversible and the same on every system | Space is freed only after purge |
| 3 | Naive Bayes with hand-set numbers | Trained classifier; fixed points | Easy to explain, and there is no real labelled data | The numbers are estimates and the evidence is not fully independent |
| 4 | Backtracking with branch-and-bound written by us | OR-Tools; greedy | Shows the course algorithm and proves the best result | Can stop at a search limit on very large inputs; then it returns the best plan found |
| 5 | Logarithmic space value | Value equal to MB | The first 100 MB matter more than the last, so one huge item does not hide everything else | The weight 10 is a choice |
| 6 | Approval stores a hash of the whole plan | A yes/no flag | Detects a plan changed after approval | Does not stop someone who edits both the plan and the hash in the database |
| 7 | Scan again before moving | Trust the first scan | Files can change between planning and approval | One extra scan |
| 8 | MCP tools can only read and plan | Give the LLM an execute tool | An LLM can be misled by file names or text | The user must approve in the CLI or dashboard |
| 9 | No LLM inside the agent | Local LLM for explanations | The rule trace already explains decisions, and the project runs offline on any laptop | Explanations are less conversational |
| 10 | Streamlit dashboard | React with an API | One Python file, enough for this workflow | Less control over the design |
| 11 | Unknown folders are ignored | Suggest large unknown files | Model weights and data are often large and irreplaceable | Some removable files are missed |
| 12 | Dashboard shows items as blocks sized by MB, and only selected items have a tick box | One large table | The user sees at once where the space is, and cannot try to approve a blocked item | Belief and utility are shown in the Why? tab instead |

## Changes made after testing

- **Attack test.** The first version counted any refusal as a success. Some attacks were refused only because the test folder was too small to be in the plan. Now each attack must be refused for its expected reason.
- **Planner comparison.** Against greedy by utility, the search was 4% to 29% better on average. That baseline was weak, so greedy by utility per minute was added. Against it the average gain is only 0.5% to 1.5%. The main benefits of the search are the space target and the proof that the plan is best.
- **Dashboard file watcher.** Streamlit watched the demo folders for changes. This was turned off because it can interfere with moving them.
- **Workspace inside another repository.** If a parent repository ignores the whole workspace, every folder looked "ignored by Git". That evidence is now skipped.
