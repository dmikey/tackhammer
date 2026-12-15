# Medium on M1

The frozen fee0d4e run used the same 300 Lite issues and source archives as medium-m1.json. The local ARM64 verifier checked submitted patches separately using targeted tests. This is a repeat evaluation, not an official score or a held-out sample.

| Metric | Earlier run | Rerun |
| --- | ---: | ---: |
| Verified | 12 | 12 |
| Patches | 93 | 91 |
| Prediction seconds summed over cases | 2753.3 | 3134.8 |
| Inference seconds | 2338.4 | 2407.1 |
| Prompt tokens | 286838 | 299031 |
| Peak MLX bytes | 2793430726 | 2763608574 |

The same 12 SymPy issues passed. Ten took no model calls. One of the 249 additional issues passed and 11 of the earlier 51 passed. Of the 91 submissions, 43 failed, 34 were blocked, two had check errors and 12 passed. The other 209 cases produced no patch. Verification ran concurrently. Machine load and other local probes varied, so timings do not isolate any one change. MLX peak excludes VM and system memory.

The 4B → 0.8B → 4B path used 887 seconds over 64 cases, yielded two submissions and verified none. Harder tasks may select this path more often. The experiment does not establish that eliminating retries would preserve accuracy. Intent and line LoRAs ran twice each. No LoRA path verified a Lite issue.

## Separate adapter check

Run PYTHONPATH=.:.. python swe/adapter_probe.py from workbench with the configured local runtime. The 12 synthetic inputs exercise known adapter task families. The probe supplies the operation for checking and compares exact Python syntax trees after the intent and line stages. The same specialist prompts and validation were used for both bare models. The adapters matched 10/12, including all four grouping examples. Both bare models matched 0/12. A rejected label ends the trial before code generation. These results do not measure general coding ability or the whole router.

The combined build adds grouping eligibility, hybrid prefix reuse and the chat repetition check after the 300-case freeze. None of those changes is measured by the 300-case report.
