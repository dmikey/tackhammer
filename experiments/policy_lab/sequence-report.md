# Sequence guard experiment

The Qwen3 0.6B repair worker combines the line adapter at 0.60 and the sequence adapter at 0.65. Qwen3.5 0.8B and 4B remain the Medium coding models. The worker only considers the pair for empty inputs when the requirement, visible source and intent model agree. The AST validator rejects edits that change unrelated expressions. A rejected pair can fall back to Line repair.

## Development measurements

The local training run used 1,240 synthetic examples from 62 identifiers and 20 expression patterns, 120 steps, rank 8 and eight layers. Validation used four separate identifiers. No SWE-bench test patches or evaluator fields were training inputs.

| Line weight | Sequence weight | Correct AST out of 12 | Decode batch seconds | MLX peak MB |
|---|---|---|---|---|
| 1 | 0 | 2 | 1.58 | 374.2 |
| 0.60 | 0.65 | 12 | 1.30 | 375.5 |
| 1 | 0.5 | 11 | 1.35 | 375.6 |
| 0.5 | 0.7 | 12 | 1.30 | 375.5 |

These are selection examples with known operation labels. Timing is one warm pass per configuration. The full routing probe passed 17 of 18 cases. The copy operation was misclassified and never reached the line model. See sequence-routing.log. A separate identity versus copying classifier remained experimental after scoring 19 correct, four abstentions and one error on 24 new prompts.

## Reproduction

Set rt to the packaged Runtime folder and roles to an empty experiment output directory. Include workbench, workbench/swe and Runtime in PYTHONPATH. Use the local MLX environment to run sequence_training.py, then python -m mlx_lm.lora --config "$roles/sequence/run.yaml". Run sequence_probe.py with that output. For sequence_routing.py use a runtime containing the reviewed adapter under workbench/lora-sequence/adapter. Run stack_progress.py with the Lite experiment directory for integrity-checked progress. Use the harness report for the final score.

The frozen stacked.SCim3Q run predates the change to allow one replan without an injected policy. Only the separate offline verifier can establish fixes. The Impulse service was unavailable during training.

## Full local SWE-bench Lite replay

The M1 run stacked.SCim3Q sealed all 300 predictions before evaluation. It used the local mini-SWE-agent adaptation and an offline Linux VM verifier. This is a local result. No evaluation patches or tests were supplied to the solver. The previously exercised subset is reported separately because it cannot serve as a fresh holdout.

| Subset | Verified | Failed patch | No patch with working baseline | Baseline blocked | Check error |
|---|---:|---:|---:|---:|---:|
| 51 previously exercised | 11 | 6 | 28 | 5 | 1 |
| 249 additional | 1 | 39 | 104 | 105 | 0 |
| All 300 | 12 | 45 | 132 | 110 | 1 |

There were 206 predictions without a patch, including 74 of the blocked cases. Among 94 candidates, 12 passed, 45 failed, 36 were blocked and one check errored. The verified IDs matched the previous medium41 run. Of all candidates, 91 were byte-for-byte identical to the previous patch, three were new, and ten previous proposals disappeared. These runs differ in runtime conditions and source. Their timings cannot isolate the effect of any adapter.

Prediction took 2,588.5 case seconds versus 4,214.8 previously. Peak MLX was 2,758,582,032 bytes versus 2,790,945,422. Verification took another 4,320.3 case seconds. Logged inference calls included 526 Qwen3.5 4B, 272 Qwen3.5 0.8B, 24 repair, two intent, two line and zero line-sequence calls. The new composition did not contribute to the measured score. The leading failures among 206 missing patches included 90 unchanged edits, 42 improperly formatted actions and 28 unexpected indentation errors. The post-freeze replan and formatting changes passed focused regression tests but were not measured by this replay.

## Qwen3.5 numbered edits

These experiments ran independently of the frozen replay and remain disabled. The first rank-8 adapter trained for 180 steps on 2,730 examples. The second trained for 420 steps on 2,855 examples with more positive edits and a revised prompt. Each evaluation included 28 edits on familiar operations, 12 on unfamiliar operations and 68 abstention checks. The required abstention output was SKIP. Echoing the original code did not count as SKIP.

| Variant | Familiar edits | Unfamiliar edits | Correct abstentions |
|---|---:|---:|---:|
| First adapter plus routed auxiliary layer | 4 | 0 | 64 |
| Revised prompt, base only | 1 | 1 | 31 |
| Revised adapter alone | 28 | 3 | 0 |
| Revised adapter plus routed auxiliary layer | 28 | 3 | 0 |
| Revised pair with experimental intent gate | 7 | 0 | 68 |

The small gate used 7,680 bytes of FP16 weights plus label metadata and the existing local encoder. It was adjusted after inspecting development mistakes. The last row is a development result only. These prototypes are unsuitable as general repair defaults. A fresh evaluation needs realistic multi-line edits, opposite intents and explicit tests that fail before the edit and pass afterward.
