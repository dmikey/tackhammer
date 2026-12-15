# SWE-bench Lite pilot on Apple Silicon

These are selected [SWE-bench Lite](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Lite) tasks, evaluated with a custom offline ARM64 guest. The [official harness](https://www.swebench.com/SWE-bench/reference/harness/) uses Docker. This is a small development experiment and carries no leaderboard score.

## What ran

Seven development tasks from marshmallow and pydicom and four selected SymPy test issues are listed in harness.py. Generate candidates using issue text and source at the pinned commit. Compare the development candidates to reference file locations after retrieval. Impulse trained a depth-three tree on 195 numeric candidate rows with task grouping. Leave-one-task-out top-file hits were 4/7 versus 2/7 for symbols. See metrics.json and locations.csv. The experimental solver combines tree scores with exact definition matches and a string-wrapper specialist. It is separate from the app's chat selector.

The initial and routed runs each solved zero first attempts. Three development baselines failed strict reproduction due to runtime incompatibility or mismatched parameterized test names. Four reproduced cleanly. After inspecting failures on pydicom-1139, two manually designed retries were run. The final variant delegates both iteration methods to the wrapped string, including its missing __next__ attribute. This matches the test's expected AttributeError. All 41 targeted tests passed. Treat this as test-informed development, not autonomous success. The development run including those retries took 62.9 seconds of machine time, excluding human iteration and environment setup.

Both strategies solved 0/4 selected test tasks. Routed took 49.7 seconds versus 37.6 seconds for symbols. The latter rejected more invalid edits before VM evaluation. There is no demonstrated improvement in successful repairs per second or per GB. See results.json. Peak GB measures MLX allocations only. Guest memory, Python RSS, caches outside MLX and the desktop UI are excluded. Timings include model startup, extraction, generation and candidate checks, exclude baseline setup, and have only a single trial. The harness uses the shared Qwen3 4B decoder with a bounded edit format. No model switching was measured.

## Reproduction

Build the app and install the guest from the main README. From workbench/swe run the following. Only run with trusted upstream data. Guest isolation is intended for the test process. The host still parses archives and patches. Inspect failed downloads before continuing.

```sh
mkdir -p data
curl -fsSL 'https://datasets-server.huggingface.co/rows?dataset=princeton-nlp%2FSWE-bench_Lite&config=default&split=dev&offset=0&length=23' -o dev.json
curl -fsSL https://dl-cdn.alpinelinux.org/alpine/v3.17/main/aarch64/APKINDEX.tar.gz -o data/index.tgz
tar xOf data/index.tgz APKINDEX > data/index
PY=../../.venv/bin/python
$PY fetch.py
$PY harness.py >baseline.jsonl
$PY harness.py marshmallow-code__marshmallow-1359 marshmallow-code__marshmallow-1343 >marsh.jsonl
$PY supervision.py
$PY repair.py dev0
$PY repair.py dev1 routed
$PY repair.py retry
$PY repair.py delegate
$PY repair.py test1 routed
$PY repair.py test0
$PY summarize_runs.py
```

Each run emits local predictions in SWE-bench JSONL format. The reporting script requires every listed regression and failing test to pass, a clean pytest exit and a reproduced baseline. Keep development output separate from test runs. The existing router.json is frozen. Reproducing inference does not require an Impulse account.

For the follow-up M1 experiment with a repair LoRA, see the [operator study](OPERATORS.md).

### Cross-repository verification

The 12 fixed Lite cases in `evidence/unseen-12.json` use separate prediction and check processes. On a Mac with the base runtime, guest and Lite metadata already installed, populate the public dependency cache from this directory with `python3 guest_profiles.py` and the checkouts with `python3 unseen.py fetch`. Run `python3 replay_bundled.py --small --unseen` or `python3 replay_bundled.py --agent --unseen`. Both use the local Impulse planner. Each output directory contains a prediction fingerprint and per-case receipts.

To recheck frozen files with a different guest environment, use the bundled Python interpreter to run `regrade.py RUN_DIRECTORY NEW_REPORT.jsonl dev` here. The last argument is the prediction basename. The verifier checks the saved membership and prediction digest before it opens the evaluation fields. It reuses the compressed dependency image within a process and starts a fresh offline VM per checkout. The large guest profile has a 2 GiB limit. The original SymPy compact suite uses 256 MiB guests.

A valid baseline requires every expected failure and all passing controls. Missing, skipped and already passing target tests cannot establish a repair. Truncated test IDs retain exact matching. The latest regrade reproduced xarray, Sphinx, SymPy, pytest, Pylint and Seaborn. Requests timed out offline, Django had a target that already passed, Flask had incomplete parameter IDs, and scikit-learn, Matplotlib and Astropy need compatible native builds. This local adapter does not implement the official Docker evaluation.
