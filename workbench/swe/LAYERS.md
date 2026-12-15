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

## Development replay after inspection

With the bundled 0.6B model, intent and line adapters, and cached Impulse policies,
the initial diagnostic replay proposed three patches and passed one strict check.
The revised diagnostic proposed five and passed three of the same twelve tasks.
Each prediction was frozen before running the targeted upstream test files in
a networkless Apple VM. The development set was inspected before writing rules.
These figures cannot measure generalization or isolate an Impulse or LoRA gain.

- 24213 used an existing equivalent-dimensions predicate identified from the traceback.
- 24152 reused an explicitly marked fix from the issue, with matching source anchors.
- 21847 changed the degree calculation.
- 24102 still failed a parser assertion. 23117 fixed the target but failed another test.
- Seven tasks received no proposal.

Prediction took 16.60 s and checking took 25.54 s, with stored baselines excluded.
Peak prediction RSS was 726 MB and peak MLX allocation was 393 MB. These overlap.
Guest memory was not measured. This gives 0.071 strict repairs/s and 0.098
repairs/s per GB of prediction RSS. See [run evidence](evidence/development12.json).

From this directory with all local assets available and networking disabled, run
`../../.venv/bin/python diagnose.py predict NAME` and then
`../../.venv/bin/python diagnose.py check NAME` with the same unused run name.
The diagnostic processes untrusted issue snippets as text. Only the isolated VM
should execute candidates. Keep the diagnostic separate from application editing.
