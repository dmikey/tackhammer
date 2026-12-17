# Adaptive Qwen3 repairs on M1

The wider batch revisits three selected SWE-bench Lite development cases where the frozen stacked run had valid failing baselines and unsuccessful patches. All three passed the local offline VM grader. These are targeted development results. No 300-case score was measured.

| Case | Repair | Failing checks fixed | Existing checks retained |
| --- | --- | ---: | ---: |
| astropy__astropy-12907 | Copy the right nested matrix block instead of filling it with ones | 2 | 13 |
| django__django-11039 | Check database DDL rollback support before emitting a transaction | 1 | 88 |
| django__django-15347 | Keep an explicitly empty message tag through serialization | 1 | 29 |

Each receipt requires a reproduced baseline failure, no missing targets, no preservation failures and a successful test process. No gold patch or grader test text enters the proposal generator. Operators were written after inspecting these issue descriptions and source trees. Each had one candidate. Qwen classified the last repair correctly and disagreed with the operator role on the other two. The experiment establishes patch correctness on the selected checks. It cannot isolate a benefit from layering, retrieval or model reasoning.

The solver keeps one Qwen3 base resident. The existing offline Impulse tree ranks source regions. Dispatch and guard LoRAs share the proposal stage, with weights adjusted by source score and classifier disagreement. Review uses separate weights and can veto. A bounded one or two candidate budget adapts to ambiguity and previous failures. SQLite stores role, explanation, patch hash and outcome. An exact rejected patch is skipped. Prior outcomes adjust rank by at most 0.15. Learning changes retrieval and routing only. No base weights or installed app files changed.

Hosted Impulse training on 480 anonymous synthetic routing rows stopped before review. The reported model usage was about $1.43 under a $10 cap. No hosted candidate was promoted.

## Reproduction

From the swe workbench with the packaged Python runtime and offline guest configured, run run_batch.py with runtime, archive root, a fresh output folder and up to four case IDs. Run feedback_batch.py grade with the frozen stacked and recovery directories and the same output. Run learn.py on completed output folders to update their shared local memory. Use a fresh folder per attempt. The local artifacts are under ../../experiments/policy_lab/adaptive-swe-v1.

The first successful batch was wider, SHA-256 e593b5a1c632eada9586c73bb1406a4a79f1e43586f4c70ee8f4cdbd441e99d1. The memory replay was sealed as 286e4d589166e27f2d96f126698ab536c6597c5133240ae6a290165b48218b5a.

Earlier Sphinx, Django and SymPy equality wins reproduced other local successes. SymPy matrix printing and Astropy FITS had passing target checks but nonzero test exits, so they received no credit.

The replay produced identical patches and independently passed all three VM checks again. All 34 workbench regression tests passed.
