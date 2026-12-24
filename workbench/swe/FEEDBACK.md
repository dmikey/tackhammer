# SWE development loop

Run these commands from the workbench/swe directory. RUN is the absolute path
to an existing frozen full run. TRIAL is a separate development directory
printed by the trial runner. Use the Python shipped with the run.

```sh
PY="$RUN/frozen/runtime/.venv/bin/python"
export PYTHONPATH=..:../..:../../inference:.
export HF_HUB_OFFLINE=1
"$PY" -B -m unittest test_feedback_cycle test_checkout_feedback test_yield_repair test_rolling_grades test_resume_lite test_contrast_retry
"$PY" -B replay_guard.py "$RUN" "$RUN/../guard-cache"
"$PY" -B run_feedback.py "$RUN" --limit 4
"$PY" -B run_feedback.py "$RUN" --match "$TRIAL/results" --probe
"$PY" -B run_feedback.py "$RUN" --match "$TRIAL/results"
"$PY" -B run_feedback.py "$RUN" --match "$TRIAL/results" --rejected-only
```

- The static replay validates existing single-file Python diffs. It never runs
  checkout code. Pass an explicit third path to replay_guard.py to use a
  specific frozen recheck directory in place of original grades.
- The probe replays source ranking and selects candidate tests. It omits
  runtime reproduction and Qwen. A selected test has not yet passed.
- The development trial chooses varied failures and a passing control if
  available. It uses existing valid baselines. It reuses prior receipts for
  identical patches and runs changed patches in the original offline verifier.
  Results appear in feedback.log and results/checks as each case finishes.
  Create results/pause to stop before the next case.
- A matched trial pins the same cases. To test other modules, include them
  in run_feedback.overlay before starting the next trial. Only listed modules
  are copied from the working tree. Remaining runtime files are linked read-only
  by convention. Keep frozen files unchanged.
- For new full snapshots, resume_lite starts a low-priority grader after
  the first prediction. It writes provisional receipts in live and waits
  for new cases. The official checker validates the full prediction seal,
  reuses matching receipts and retries infrastructure errors. Older snapshots
  keep their original grading code.

Treat these trials as development measurements. Do not use evaluator tests,
gold patches, or grading diagnostics in solver prompts. Only a complete sealed
report gives a full-cohort result.

For an isolated substitution experiment, run
`"$PY" -B run_feedback.py "$RUN" --anchor-only --limit 4`.
This skips the full agent and starts from fresh source discovery on cases with
valid baselines and no previous patch. Add `--match "$TRIAL/results"` to
compare the same inputs across revisions. A partial comparison of sealed runs
uses `"$PY" -B compare_lite.py "$OLD" "$VERIFIER_DIGEST" "$RUN" grades --partial`.
Pending means no receipt yet. Blocked means the unmodified checkout did not
provide a valid baseline. Remove --partial for final reporting.
