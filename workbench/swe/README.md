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

## M1 cross-repository follow-up

[Per-case outcomes, hashes and timings](evidence/m1-repair-round.json) cover two distinct sets of twelve tasks. The first set was previously observed. The replication set uses one additional issue per repository, chosen by sorting the remaining IDs by SHA-256 of `replication-1:` plus the ID, without consulting patch content or outcomes. We excluded earlier cohorts and cached task archives. The manifest is frozen in [replication-12.json](evidence/replication-12.json).

| Local run | Valid baselines | Patches | Verified repairs |
| --- | ---: | ---: | ---: |
| Development SymPy, 0.6B | 12 | 12 | 12 |
| First cross-repository set, 0.6B | 7 | 2 | 0 |
| First cross-repository set, 4B | 7 | 5 | 1 |
| Replication set, 4B | 3 | 3 | 0 |

Seaborn passed the failing test and two controls on the first set. Scikit-learn built from the checkout in the guest with its supported system Joblib option. Requests ran with HTTPBin on guest loopback, with four failing controls. Django already passed one target. Flask had missing exact test IDs. Astropy and Matplotlib still need working native builds. Keep these cases in the denominator and report blocked baselines separately. The local replay generates a single-file diff and seals it before grading. The app's joint review path for explicitly named Python files was tested separately.

From this directory, after preparing the existing dataset and runtime, use a private local cache outside synced folders. Only the dependency fetch and source download require a network connection.

```sh
export TACKHAMMER_WHEEL_CACHE="$HOME/Library/Caches/Tackhammer/wheels"
export TACKHAMMER_VM_CACHE="$HOME/Library/Caches/Tackhammer/boot"
python3 guest_profiles.py
python3 -c 'import json, cohort; list(map(cohort.download,json.load(open("evidence/replication-12.json")).items()))'
python3 replay_bundled.py --agent --replication
```

The optional boot cache retains immutable runtime layers only. Each test starts in a new VM. The cache checks runtime, archive writer, package lock entries, boot code and image integrity. Reopening the Seaborn prefix took 0.062 s after a 2.376 s build. This excludes VM startup and test execution.

The development replay took 57.37 s under storage contention versus 36.41 s previously. Synthetic suffix lookup used seed 42, three alphabets of 8, 128 and 10,000 tokens and a repeated tail. All 10,236 decisions matched with unchanged peak Python allocations. Packed KV expansion on Metal used 8 heads, width 128 and 8-bit groups of 64. The measured change affects capacity growth only. These isolated timings do not establish an end-to-end inference gain.

## Full Lite replay on Apple Silicon

The local ARM64 verifier uses the published test patch and test IDs. This is a
local adaptation. Official SWE-bench scoring requires the upstream harness.

Use the packaged Python 3.12 interpreter from this directory. Supply a fresh
run directory with the full untruncated Lite test split in data/test*.json
(dataset viewer rows format) and the prepared data/runtime2.tar. The model
weights, Impulse routing files and signed ImpulseGuest must be available as
for the smaller replays. The first two commands use the network to cache
public dependencies and pinned source archives.

```sh
export TACKHAMMER_WHEEL_CACHE="$RUN/wheels"
export TACKHAMMER_VM_CACHE="$RUN/layers"
python guest_profiles.py
python lite300.py fetch "$RUN"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
sandbox-exec -p '(version 1)(allow default)(deny network*)' "$(command -v python)" -Bu lite300.py predict "$RUN" --small
sandbox-exec -p '(version 1)(allow default)(deny network*)' "$(command -v python)" -Bu lite300.py check "$RUN" --small
python lite300.py report "$RUN"
```

Set RUN to an absolute directory before exporting the cache paths. Omit
`--small` from both stages for 4B. Use one writer per run directory. Resume
by repeating the same command. `--limit N` bounds new work in a stage.
A changed model, archive, dataset or hashed source requires a new run directory.
Retain the original checkout to resume. Verification seals all 300 predictions
before running clean baselines, then checks nonempty candidates on valid
baselines. The agent sees only issue text and the pinned source tree.
A blocked environment, missing patch, failed check or pending case earns no
credit. The 51 previously selected cases and 249 additional cases are reported
separately. This split tracks local experiments and cannot establish model
training provenance.

### M1 development and cross-repository checks

[Recorded results](evidence/joint-m1.json) cover a separate 0.6B development
replay (12/12) and two 4B cross-repository replays (1/12 and 0/12).
The cross-repository sets reproduced 7 and 9 clean baselines respectively.
Both sets have already been inspected. Their timings use the final cumulative
prediction timestamp. Summing those timestamps in older reports overstated
the time required. The compact development replay also used three workers,
so the two development timings do not isolate VM sizing.

Multi-file repair currently requires two to four explicitly named Python
source files and evidence of a joint request. Each step checks the cumulative
patch against the untouched checkout. A failed step discards the whole patch.
A two-file offline smoke test passed. Neither 4B set exercised that path.

To test a revised guest against frozen predictions, run
`python lite300.py recheck "$RUN" --repo django/django` under the same
network restriction. Omit the repo filter to recheck the entire set.
This verifies the data and prediction hashes, then saves receipts under
a separate verifier digest in rechecks. The original report stays intact.
Do not combine the best individual outcomes across verifier versions.

Use `python lite300.py report "$RUN" --verifier "$DIGEST"` with the full
SHA-256 directory name printed by recheck. This verifies the prediction
seal and reports only receipts for that verifier. Cases outside the
selected run remain ungraded. The default report uses the original grades.

### Full M1 Lite run

[Local results and verifier breakdown](evidence/lite-300-m1.json) include all
300 frozen predictions. The 0.6B run produced 50 patches. All 12 verified
repairs came from previously tried SymPy tasks. Of the 249 additional tasks,
143 had blocked baselines, 95 had no patch, 10 failed and one hit a check
error. No additional task verified. This is an offline ARM64 adaptation,
not an official SWE-bench score. The 11 successes in the separate 116-case
environment recheck overlap the original run.

### Rechecking blocked environments and evaluating additional cases

Use a separate run directory for each solver configuration. Preserve the
original manifest and predictions. With the full dataset and archives
available in the new run's data directory, run the following under the
same offline restriction as above.

```sh
python lite300.py recheck "$RUN" --blocked-only
python lite300.py predict "$NEW_RUN" --additional
python follow.py "$NEW_RUN"
python lite300.py report "$NEW_RUN" --additional --verifier "$DIGEST"
```

The first command selects blocked baselines from the original grades.
The other commands cover the 249 cases outside the original 51 development
and replication cases. The follower can start after prediction writes its
manifest. It waits up to ten minutes for each prediction, locks its hash
before testing, and runs the guest only for submitted patches. Resume with
the same command if interrupted. Use the digest printed by the follower.
In this report ungraded cases have no candidate once all patches are checked.
For already sealed runs, recheck also accepts `--patches-only`.

[Recovery results and planner measurements](evidence/lite-recovery-m1.json)
keep each verifier separate. The compiler-enabled Astropy recheck overlaps
the blocked set. A recovered baseline only establishes that the test
environment reproduced the expected failure and passing controls.
