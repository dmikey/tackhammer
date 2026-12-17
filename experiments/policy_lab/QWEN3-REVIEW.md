# Qwen3 adapter checks

## Planning

Medium drafts and revises the work. Qwen3 0.6B scores four possible labels in one pass. Only non-pass suggestions at confidence 0.97 or greater are shown to Medium. The reviewer has no tool access. Tool authorization remains separate.

The original training corpus includes 1,664 unique prompts. Continued training mixed 768 multi-step contrasts with 512 replay prompts. Validation contains 256 original and 128 multi-step prompts. The 256 test prompts use the original generator on separate scenarios. Synthetic contrasts share templates. The test results were seen before calibration, so this is a development comparison.

| Candidate | Validation | Test | Correct hints on test |
| --- | ---: | ---: | ---: |
| Earlier rank 8 | 240/384 | 208/256 | 107/107 |
| Expanded rank 8 | 258/384 | 185/256 | 79/79 |
| Expanded rank 8 with label calibration | 298/384 | 215/256 | 71/71 |

The calibrated model offers fewer hints. A correct classification does not establish a complete plan or a verified tool action. The rank 4 expanded candidate scored 249/384 before calibration. The packaged rank 8 BF16 copy matches all 48 tensors after runtime conversion and uses 1,184,729 bytes on disk and 1,179,648 bytes of active adapter memory. No speedup claim.

Use train_plan.py then fit_verdict.py for the initial run. Use train_plan.py --expanded with a fresh destination and fit_verdict.py with the original verdict directory as its second argument for continuation. Run blend_plan.py and calibrate_plan.py on the expanded directory with previous and verdict subdirectories. The expanded checkpoint is mix8. Use compact_plan.py to export verdict to selected against model-fast. Run eval_plan.py with the expanded directory, split, selected and --calibrated. Use score_plan.py on the output JSON. Run model scripts from the runtime folder with its MLX interpreter.

## SWE development

Use the repair-threshold dispatch features from the same model and adapter. Run workbench/swe/fit_margin.py against repair-threshold with a fresh output directory. Run fit_consensus.py with the original combined adapter, the margin candidate, the dispatch cache and a fresh destination. The two heads share a forward pass. A prior guard decision survives when the challenger margin against guard is at most four logits. The margin was selected using development inputs. The experimental head is separate from the packaged runtime.

| Input and candidate | Routing | Boundary subset | Separate suite |
| --- | ---: | ---: | ---: |
| Previous live combined | 190/230 | 39/40 | 12/20 |
| Margin only, cached | 193/230 | 36/40 | 12/20 |
| Consensus, cached | 195/230 | 39/40 | 12/20 |
| Consensus, stripped context | 182/230 | 37/40 | 12/20 |
| Consensus, full and bounded live runs | 196/230 | 39/40 | 12/20 |

The 40 boundary cases are included in 230. These repeatedly inspected examples are routing checks, not SWE-bench scores. fit_observations.py tested an additional correction from observation_pairs.py. It lost a boundary case and remains experimental. The three replayed patches matched earlier verified patches byte for byte, including Django where the model suggested a different strategy and a single source transformation was available. They are not new repairs.
