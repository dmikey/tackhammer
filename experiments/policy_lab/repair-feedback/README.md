# Repair feedback on 37 newly patched Lite tasks

The local Tackhammer harness confirmed two additional fixes on previously failed tasks. The input is the difference between two frozen-source prediction directories, with 270 completed predictions in the second. That run was interrupted by request and never sealed as a full run. Each small batch was sealed before grading. These are development iterations on known tasks, not a new 300-case score.

| Original candidate outcome | Count |
| --- | ---: |
| Tests failed | 23 |
| Baseline could not establish the expected failures and passes | 13 |
| Patch broke test startup | 1 |
| Verified | 0 |

Four earlier checks were matched by ID and exact patch and the remaining 33 were evaluated in batches of at most four. One VM startup failure was retried successfully. The sampler now includes 11 candidates previously skipped because their traces lacked the recovery flag. The first four grades only retained paired status. Among the 20 failed patches with detailed receipts, 13 left the defect unresolved with the preservation checks intact. Seven also lost passing tests or failed to collect them. Failures included edits to unrelated methods, incomplete updates to sibling declarations, changed exports instead of missing methods, and checks after the operation that already failed.

## Development rounds

GPT-6.3 Astra Medium wrote independent contrastive Python exercises. Qwen3 0.6B learned a five-way decision from issue, attempted edit, and source observations. The original training used 240 examples. The second round used 160 new short observations plus 160 rehearsals. Both used rank 8 on eight layers, 100 updates, batch size four. Only adapter weights changed. On 40 fresh short reports, strategy selection rose from 21 to 32 correct. The older focus adapter has incompatible labels and its score is not a comparator.

The first repair round proposed three alternatives. None verified. The refined pipeline evaluated all 37 as candidates, submitted eight alternatives and left 29 without a new edit. Two failed and four were baseline-blocked. Two met the unchanged strict verifier. No reference diff, benchmark ID, or grading test was used in training or passed to the proposal function. Strategies were designed after inspecting public issues and attempted patches. This is not blind evaluation.

| Verified change | Initially failing | Previously passing | After repair |
| --- | ---: | ---: | ---: |
| scikit-learn-13439, delegate length to the sequence used for slicing | 1 | 40 | 41 passed |
| scikit-learn-13497, validate the string mode before array conversion | 1 | 7 | 8 passed |

The small adapter recommended the correct strategy on both wins. Each had a single applicable source transformation, so these gains cannot be attributed to training alone. The local solver uses structural edits and optional Qwen3.5 4B text proposals. It does not automatically apply edits to user projects. One generated edit referenced a nonexistent attribute. The subsequent receiver check is covered by unit tests and was added after the measured batch.

Three Django alternatives passed patched suites of 22, 29 and 178 tests. Two baselines already passed some expected failures and the third failed during setup. All three remain blocked. The adapter disagreed with the chosen rule or abstained on these cases.

## Evidence

See results.json for paired statuses, seal digests and adapter choices. The two verified diffs are alongside it. The local refined directory contains development weights with SHA-256 1427c2fbf058f35b4a07b36eff27bb27cb900fe24648823fce0904a0bd8201fd. They have not been installed. The combined regression suite passed 74 tests. The small-batch evaluator lives in workbench/swe/feedback_batch.py and the pairing checks live in feedback_report.py. The training entry point is train_focus.py with --repair and optionally --refine followed by the first adapter directory.
