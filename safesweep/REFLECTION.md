# Reflection

## Challenges

- **Belief and permission are different.** A `dist` folder with a password file is almost certainly generated, but it must not be moved. This is why logic and probability are separate.
- **Files change after approval.** The agent scans again and compares fingerprints before moving anything.
- **Fair evaluation.** The first attack test and the first greedy baseline both made the system look better than it was. Both were corrected.

## Limitations

- The test workspaces are synthetic and were designed together with the system. Results on real folders may be different.
- A generated folder with a hand-edited file of an ordinary type is still selected. This caused all 26 mistakes in the evaluation. Quarantine makes it recoverable until purge.
- Without Git, real build output reaches only 79% belief, so the balanced profile keeps it. This caused all 17 missed items.
- Bayes numbers, harm values and rebuild times are estimates.
- Rebuild commands are suggestions and were not executed. A package may have disappeared from the internet.
- Development was tested on Linux. The CI file also runs the tests on Windows, but that has not been confirmed yet.
- Do not run two SafeSweep sessions on the same folder at once.

## Lessons learned

- Combining methods worked better than either one alone: 26 unsafe items, against 73 for logic only and 225 for Bayes only.
- An optimal algorithm is not automatically much better. A good greedy method came within about 1.5%.
- A test that passes for the wrong reason is worse than no test.

## Future improvements

- Detect files in generated folders whose modification time is very different from the rest
- Learn the Bayes numbers from items that users restore
- Support more languages
- Compress old logs instead of moving them

## Personal reflections

TODO: each member adds two or three sentences in their own words.
