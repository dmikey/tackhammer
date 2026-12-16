# M1 Medium replay 41

The local ARM64 verifier evaluated 101 submissions from a repeat of 300 SWE-bench Lite issues.
The issues, archive digests, order and cohort split matched run 40. The agent received no grading
tests or solution patches. These are local targeted checks, not an official benchmark score.

| Measure | Run 40 | Run 41 |
| --- | ---: | ---: |
| Verified | 12 | 12 |
| Submitted | 89 | 101 |
| Failed | 44 | 52 |
| Blocked before grading | 32 | 36 |
| Check error | 1 | 1 |
| No patch | 211 | 199 |
| Prediction seconds summed | 2,459.47 | 4,214.77 |
| P95 prediction seconds | 14.90 | 26.67 |
| MLX peak bytes | 2,758,582,032 | 2,790,945,422 |

The same 12 SymPy cases passed, including 10 that did not use inference. One of the 249 additional
cases passed. The 12 additional submissions produced eight failures and four blocked checks.
Of the 207 cases that replanned after repeated edits, 10 submitted a patch and none passed.
The Qwen3 repair adapter ran 23 times and supplied six source-compatible hints. None of those
six cases passed. Intent and line adapters ran twice each. Neither Qwen3.5 LoRA ran.

The localized alternative was recorded 28 times but the retry window closed before a switch.
No submitted issue exercised the fenced assertion check. An independent offline VM smoke test
reproduced the failure, rejected an incorrect change, then accepted the correct change.
The subsequent source revision also accepts explicit Python console assertions and reserves
attempts for alternate regions. Those changes have unit tests but are outside the 300-case score.

The frozen run used an experimental extra replan, a 64 MiB large hybrid allocation-cache limit,
and a shorter initial action budget. The expensive extra replan and cache change were not promoted.
Concurrent local probes, VM verification and machine load affect timings. MLX peak excludes the VM.
The five later operations adapters and the paired development controller were outside this run.

See [results](medium41.json), [paired transitions](medium41-comparison.json) and
[development experiments](../../../experiments/policy_lab/README.md).
