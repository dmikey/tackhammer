# Small-model repair experiment

The previous 11 SymPy Lite issues were used for development. The 12 highest remaining instance IDs were selected by next_suite.py before the run. Issue titles had been visible during inventory. This is a targeted local evaluation with upstream tests in the Apple VM. There is no official SWE-bench score.

| Slice | Proposed | Strict passes | Prediction | VM check phase | Peak MLX | Peak prediction RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Previous 11, layered | 5 | 2 | 10.58 s | 40.56 s | 393 MB | 709 MB |
| Fresh 12, light | 0 | 0 | 18.33 s | 0.09 s | 393 MB | 714 MB |
| Fresh 12, layered | 1 | 0 | 19.80 s | 5.41 s | 393 MB | 713 MB |

Timings include cold worker startup, selection, checkout extraction and proposal. Verification runs only for patches. Baseline preparation is separate. Memory figures exclude the guest. The development arm completed 0.039 strict repairs/s, or 0.055 repairs/s per GB of peak prediction RSS. Both fresh arms scored zero on both metrics. The previous light baseline passed one of the 11.

The two strict passes were 18532 and 20154. Two other development patches resolved the listed tests but the test file still failed on legacy XFail handling. They remain failures. A fifth had a non-reproducing baseline. All 12 fresh baselines reproduced. The single proposal on 22005 changed a collection without fixing the failed test. The line specialist matched six constrained replacements in development and none on the fresh slice. The cached Impulse file policy reranked candidates. Template cues and AST operators also contributed, so these results do not isolate a model gain. Keep this experimental route out of default editing.

From the repository root, run `.venv/bin/python workbench/swe/specialist_data.py` and train with `.venv/bin/mlx_lm.lora --config workbench/lora-intent/train.yaml`, then repeat for lora-line. Use locally provisioned models with networking disabled. In workbench/swe, next_suite.py fetch is the one-time online source setup. Run next_suite.py baseline into next-base.jsonl. Run next_trial.py predict NAME fresh light and next_trial.py predict NAME2 fresh layers before using check in place of predict with the same arguments. Use unique names for each run. The dev suite uses frozen-base.jsonl. The diagnose.py follow-up uses issue evidence inspected after scoring, is unscored, and must never count as fresh.
