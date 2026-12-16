# M1 Medium replay of SWE-bench Lite

All 300 cases used the same issues, archive hashes, ordering and 51/249 split as medium29.
This is a repeat evaluation with targeted offline ARM64 VM checks. It does not establish an official SWE-bench score.
The solver received issue text and base source. Verification ran separately after each prediction was frozen.

| Metric | medium29 | medium40 |
| --- | ---: | ---: |
| Verified | 12 | 12 |
| Submitted | 91 | 89 |
| No patch | 209 | 211 |
| Failed checks | 43 | 44 |
| Blocked baselines | 34 | 32 |
| Check errors | 2 | 1 |
| Prediction seconds summed over cases | 3134.81 | 2459.47 |
| Inference seconds | 2407.13 | 1987.68 |
| Median prediction seconds | 10.18 | 8.31 |
| P95 prediction seconds | 20.92 | 14.90 |
| Peak MLX bytes | 2763608574 | 2758582032 |

The same 12 SymPy cases passed, 11 from the earlier 51 and one from the additional 249.
Ten passed without inference. Of 13 changed patch outputs, none added a verified repair.
Only one multi-file attempt was recorded. Of 211 no-patch outcomes, 88 ended with an unchanged edit,
47 with invalid action format and 31 with unexpected indentation.

The snapshot used the installed runtime, the committed locator at 015e4e9 and the new single-statement
recovery. Both native Qwen3.5 adapter configs and weights were fingerprinted. Neither recorded an
inference call. The older intent and line adapters each recorded two. Timing includes changes to
the runtime and machine load. The VM and OS are excluded from MLX peak. The runner and follow script
hashes differ between runs. Guest runtime, harness, guest checks, packages, profiles and regrade hashes match.

Reproduce the paired comparison from workbench/swe with packaged Python and the two sealed run folders.
Use the verifier hashes in medium-impulse-m1.json and medium40.json respectively.

```
python compare_lite.py "$OLD" "$OLD_VERIFIER" "$NEW" "$NEW_VERIFIER"
```

The next experiment should measure how often the agent selects a relevant source region and
produces a valid changed statement on independent development issues before spending another full replay.
