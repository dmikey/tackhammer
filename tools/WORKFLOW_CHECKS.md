# Native specialist checks

Use a fresh output directory on the same volume as the installed Tackhammer app. The staging script clones the app, adds an offline probe and signs the clone locally. The original app and public feed stay unchanged.

```sh
cd tools
python3 -B stage_workflows.py /private/tmp/specialist-check-new
python3 -B run_workflows.py /private/tmp/specialist-check-new
python3 -B -m unittest test_workflow_gate test_trials test_promotion
```

The screen sends a pair of inputs per specialist through the native verification runner. It checks component results. Some paths select labels, some produce edits, and mail must render an unsent draft. Conversational generation uses each arm's own history. Classification checks can be independent. Legacy code and multilingual repair weights require a forced selection. The tests never authorize mail, browser actions, scheduled execution or public updates. A skipped adapter has a null score. Review raw outputs for factual and writing quality.

## Release host

The promotion command in SPECIALIST_RELEASES.md additionally requires `--workflow-tasks FILE` before publishing. Use at least 12 new JSON lines. Each line contains a pair of triples of task text, source text and expected output. Use the corresponding specialist in workflow_cases.py to see the format. Reserve separate inputs for model checks and native checks. Never reuse the screen cases. Include every training and validation split. The installed release must match the public release. The comparison app uses the frozen candidate, leaving the active selection unchanged.

An exact match accepts a string or structured result. A string starting with + denotes required fragments separated by semicolons, with ! for forbidden fragments. Fragment checks alone are insufficient for judging creative quality. Review sampled answers independently before running the publishing command. A missing result, wrong version, unexpected checkpoint digest, lost passing turn, fallback, error or tie blocks promotion. A model-only report cannot authorize a release. The separate native report records the second check.
