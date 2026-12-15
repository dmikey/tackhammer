# Python repair experiment on Apple Silicon

## Results

One autonomous pass on a selected set of 11 previously unattempted SymPy problems. Ten had reproducible baselines. The failed baseline stays in the denominator. This is a local harness result.

| Approach | Reference files | Reference spans | Patches | Solved | Total seconds | Peak MLX GB | Repairs/s/GB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Previous routed pilot | 4 | 3 | 6 | 0 | 122.82 | 2.520 | 0 |
| New operator LoRA with 4B fallback | 9 | 6 | 5 | 1 | 73.96 | 2.529 | 0.00535 |
| Operator LoRA only | 9 | 6 | 2 | 1 | 19.31 | 0.393 | 0.13196 |
| Same operators without LoRA or fallback | 9 | 6 | 0 | 0 | 8.89 | 0.387 | 0 |

The successful patch on sympy__sympy-20154 copied a mutable dictionary at four yield sites. Both failing tests and all 40 listed regression checks passed. Pytest reported success on the full 43-test file. The small-only run completed 3.83 times as quickly with 84.5% less peak MLX allocation than the new fallback run, but it declined 9 tasks. Those ratios are sample-specific, and the two successes are the same problem. In the fallback arm, five reproducible tasks received no patch, three patches left tests failing, and one broke an existing test. The main remaining limitation is converting localized code into correct changes.

[Per-task outcomes](operator-results.json) · [Run fingerprints](evidence/) · [Verified case](evidence/verified.json)

### Offline replay

With the same downloaded weights, network access denied by macOS for solver and verifier subprocesses, and no guest network device, a repeat run reproduced the same predictions and pass. [Replay results](evidence/network-denied.json) report 19.27 seconds for solving and candidate verification with 0.3925 GB peak MLX. Untouched baseline checks are rerun separately and take additional time. This repeats the original tasks and adds no new successes.

## Failure analysis

The historical routed solver selected a block intersecting a reference edit in only 2 of 11 pilot tasks. One produced malformed JSON, the other an unchanged edit. Those 11 tasks, including the four old SymPy test cases, are now development data. Overlap is a localization diagnostic. It cannot establish correctness or rule out alternative fixes.

The new retriever looks for named definitions and scores complete functions using title, call, path, stack and class cues. It falls back to a broader scan. The function extent heuristic stops at the next definition. The editor only receives issue text and the pinned source tree. It can produce a constrained syntax edit or ask the larger checkpoint to rewrite a single executable line. It cannot repair arbitrary multi-file bugs.

Impulse trained a depth-three function classifier on 275 numeric candidate rows. Three of 11 groups lacked any positive among their 25 candidates. Leave-one-task-out selection hit 2/11 versus 3/11 for the first candidate. These are training-service validation results, not certified final scores. The tree is recorded as a diagnostic only. See [validation](focus-metrics.json) and [tree](focus-tree.json). The new retriever also uses exact callable anchors, which were not the grouped classifier's baseline. No claim of learned localization gain is warranted.

The MLX repair LoRA uses 420 synthetic prompts and eight validation prompts. It selects a repair family and does not write code itself. The base model selected 2/8 and the adapter selected 7/8 with median warm selection times of 60 and 63 ms respectively. These small sets share templates. Inputs were designed after seeing issue titles. No reference solution was used to train the adapter. The model can choose the wrong operation. For instance, sorting a symbolic expression may not be well-defined. Always review proposed patches.

## Evaluation protocol

The sample contains all 11 remaining SymPy Lite test issues with an empty-argument callable in the title. Titles informed cohort selection and specialist design. These are fresh solver runs on selected tasks, not a blind or representative benchmark. No gold test output or patch enters the solver. Task selection, generated interventions and review of preliminary development results required human work. Each evaluated pass generates all patches before candidate testing and makes no test-driven retries. A baseline run identifies environment problems before scoring. One untouched checkout failed test_hash and remains in the denominator as unsolved.

The previous solver and the new solver use the same pinned checkouts, offline VM and test policy. The evaluator restores legacy collections aliases for Python 3.10, runs the files selected by the upstream test patch, and requires all named tests to pass plus a zero pytest exit. Legacy SymPy XFail exceptions can be reported as failures by pytest. We keep those strict results. The VM is separate from the normal patch preview. These results do not use the official Docker harness.

The measured elapsed time adds full solver and verification process timers, including model imports, switching, extraction and guest checks. It excludes downloading, training, unmodified baseline reproduction, shell startup and cleanup after the final timer. Each arm runs once, sequentially. The small-only and unadapted arms are post-hoc ablations on the same tasks. They abstain whenever no constrained patch is available. Peak MLX and peak solver RSS are separate high-water marks. They overlap and exclude the guest's configured 384 MiB, the UI and other host processes. Repairs per second per GB divides solved tasks by elapsed seconds and peak MLX GB. It is not an integral of memory usage.

## Reproduce

Follow the [pilot setup](README.md) to prepare the guest and data, then run from workbench/swe in a new checkout. Prediction logs remain local. Each experiment uses exclusive file creation to avoid overwriting evidence.

```sh
PY=../../.venv/bin/python
$PY cohort.py fetch
$PY cohort.py > frozen-base.jsonl
$PY test_mutations.py
$PY operator_check.py
$PY attached_smoke.py
$PY compare_pilot.py
$PY trial.py check pilot
$PY trial.py predict fresh
$PY trial.py check fresh
for arm in light unadapted; do
  $PY ablate.py predict "$arm"
  $PY ablate.py check "$arm"
done
$PY report_trial.py pilot fresh light unadapted
```

The generation manifests are archived in evidence/. Local model downloads are pinned by setup_models.py. To retrain instead, run the following in the repository root. This replaces the local repair adapter. Save existing weights first if you want to retain them.

```sh
.venv/bin/python workbench/swe/train_repairs.py
.venv/bin/mlx_lm.lora --config workbench/lora-repair/train.yaml
```
