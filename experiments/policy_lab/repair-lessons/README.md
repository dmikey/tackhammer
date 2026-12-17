# Qwen repair lessons and matched replays

Local development run on December 16. These are selected retries from a previously examined cohort. They do not estimate performance across SWE-bench Lite.

## What changed

Astra Medium supplied contrastive teaching examples for choosing a next repair step. Qwen3 0.6B trained on 200 new examples mixed with 200 earlier examples for 100 updates. The rank-8 adapter covers eight layers. It advises on strategy. Python syntax checks separately locate changes and construct candidate edits. The experiment changed both components, so the measured gain cannot be assigned to the weights alone.

| Strategy test | Prior | Candidate |
|---|---:|---:|
| New examples | 18/40 | 36/40 |
| Earlier suite A | 24/40 | 38/40 |
| Earlier suite B | 32/40 | 34/40 |

Four new examples requiring abstention still triggered a guard suggestion. Keep the adapter experimental. The next training batch should contrast genuinely missing evidence with actionable precondition failures.

## Small batches

Three batches of 4, 4 and 1 yielded two new edits. Two repeated earlier suggestions and five produced no candidate. The router suggested protocol on both new edits.

* Django 14787 passed strict local verification. The earlier edit broke startup. Wrapping a bound method in a partial lost metadata. Preserving the metadata with update_wrapper fixed the failing test and preserved 20 others.
* Astropy 6938 discarded a returned value. Writing the result back through the existing array changed both failing targets to passes and preserved 11 checks. The 107-test file still exited with status 1. Building the native extensions exposed pytest nose teardown and NumPy tostring deprecations treated as errors. The original and rebuilt runs used the same sealed batch. This remains a strict failure.

## Django baseline investigation

The strict checker requires all expected failing tests to fail before applying the patch. Two baselines already passed some targets. A third stopped during startup. A separate verifier extracted clean copies for the original suite, added regression tests, applied the sealed production patch with those tests, then repeated the unpatched regression run. It checked for lost coverage and changes to skipped tests. No strict grade was overridden.

| Django issue | Original | With regression tests | Patched | Unpatched replay |
|---|---|---|---|---|
| 11099 | 22 passed | 2 failed | 22 passed | Same 2 failed |
| 12908 | 27 passed, 2 skipped | 1 failed | 27 passed, 2 skipped | Same 1 failed |
| 14672 | 166 passed, 10 skipped | Startup TypeError | 168 passed, 10 skipped | Same TypeError at reverse_related.py line 139 |

The three paired checks show local repair evidence. Their strict baseline status remains blocked.

## Evidence

summary.json includes SHA-256 digests, strategy confusion counts and test outcomes. The paired and round folders contain the sealed batches and receipts. The legacy folder records the Astropy recheck. tests.log records the 81 regression checks. The adapter directory contains the development weights and settings. No production model was replaced.
