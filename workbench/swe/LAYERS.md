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

## Structural repair replay

The [refined run](evidence/refined12.json) passed 9 of 12 strict checks on
the same inspected SymPy issues as the [earlier run](evidence/development12.json).
The first structural pass reached 7. The next pass fixed two-line vector labels
and subscripts on symbolic root indices. These are development results from
targeted upstream tests in offline Apple VMs. The issue text and diagnostics
were used to design the rules, so this is not a held-out or official score.

| Development run | Proposed | Strict passes | Predict | Verify | Repairs/s | Repairs/s per GB of prediction RSS |
|---|---:|---:|---:|---:|---:|---:|
| Earlier | 5 | 3 | 16.60 s | 25.54 s | 0.071 | 0.098 |
| Refined | 12 | 9 | 13.42 s | 64.23 s | 0.116 | 0.160 |

Peak RSS during prediction was 726 MB and peak MLX allocation was 393 MB.
Do not sum these overlapping measurements. VM memory and preparation of
the cached failing baselines are excluded. Additional VM checks cost about
39 seconds. This comparison uses one timed run per row.

All earlier passes remained. Six more passed with source transformations.

| Task | Change |
|---|---|
| 20590 | Follow imported base classes to find the unslotted mixin |
| 20639 | Restrict radical notation and render symbolic indices with the pretty printer |
| 21612 | Parenthesize a reciprocal in a denominator |
| 22005 | Reject an underdetermined polynomial basis before returning partial solutions |
| 22714 | Use a realness predicate when evaluation is disabled |
| 23191 | Attach the vector label to the outer delimiter only once |

The [next replay](evidence/boundary12.json) passed **12/12** under the same
strict criteria. All 12 original baselines reproduced. Prediction took 14.46 s
and verification took 77.31 s with peak prediction RSS of 728 MB and MLX
allocation of 415 MB. A second run took 128.36 s and reproduced the same
prediction hash and 12 strict passes. Runs overlapped during cache recovery,
so these timings are unsuitable for a speed comparison.

We inspected failures and added three targeted transformations. The parser
preserves recognized single-argument named calls around Unicode expressions
while leaving ordinary implicit products alone. The array change accepts
integer indices on one axis, retaining rank checks. It fixes a separate
baseline failure alongside the empty-input bug. The modulus change avoids
expanding real arguments back into the same absolute value calculation.
These rules run in the development solver. They bypass some adapter
decisions and provide no evidence of a training gain or fresh-task accuracy.

### Reproduce on an Apple Silicon Mac

With the 12 source archives, test metadata, runtime2.tar and next-base.jsonl
already cached, run `python3 -B replay_bundled.py` in this directory.
The default installation is ~/Applications/Tackhammer.app. Use `--app PATH`
for another installation. The runner links the existing bundled model files
into a temporary directory. Both prediction and verification run with
networking denied. It stores predictions, hashes, traces, checks and a
report under a unique runs/development-* directory. Only the VM runs
checkout code. No model weights or application files are changed.

The earlier 9/12 solver also reproduced its prediction hash and all 12
pass/fail decisions in 78.82 seconds.

## Verifier cache on M1

A paired replay of the same 12 inspected development predictions took 65.98 s for verification before caching and 61.91 s after caching. Peak verifier process RSS fell from 203 MB to 129 MB, excluding guest and prediction memory. Each patch still receives a clean offline guest, its own checkout overlay and all targeted upstream checks. Only the compressed boot and dependency archive is reused. A separate full replay took 71.09 s including prediction with 11 cache hits and 12 strict passes. These single runs measure development performance. The fresh first-pass result above remains unchanged. This replay uses the local SymPy solver, separate from the mini-SWE-agent selected-file workflow.
