# Missing values and repair localization

Four targeted development cases from the earlier failed-patch set now pass the local Tackhammer Lite harness. Each trial used one case. Original archives and predictions stayed frozen. No full-run score or independent holdout is implied.

| Case | Correction | Failed targets now passing | Required checks retained | Receipt |
|---|---|---:|---:|---|
| Sphinx 8595 | Distinguish an explicitly empty collection from missing configuration | 1 | 0 | new16 |
| Django 12747 | Omit zero entries on both shortcut and accumulation paths | 3 | 49 | new26 |
| Django 14411 | Follow the inherited label hook's missing-ID contract | 1 | 83 | doc31 |
| Astropy 14995 | Handle a missing field on a present second operand | 1 | 179 | new7 |

Three passed on the first new attempt. Django 14411 initially returned an empty string. After inspecting that test failure, I required the inherited documentation to specify the absent value and retried with None. This is a guided retry. The first receipt remains in new31. Sphinx has only one target and no additional preservation checks.

The previous adapter with the original retry path proposed no edits for these four cases. The new source analysis examines Python syntax and contracts outside the original file. It uses the saved local Impulse tree to score edit locations. The solver contains no benchmark IDs and consumes no reference patches. Testing exposed the expected value in the guided retry. Both retrains and the previous adapter generated identical final patches with the improved search. Verification was shared for byte-identical patches. The gains are attributable to the source analysis. The LoRA advises and may abstain.

## Qwen3 0.6B

Astra Medium supplied 40 original training reports, 10 development reports and 20 evaluation reports. Training used synthetic examples only. The first update mixed these lessons with earlier examples for 160 training rows. The second emphasized causal evidence, traces and type dispatch for 320 rows. Both used batches of four and left base weights unchanged. Impulse returned HTTP 503 throughout. No fresh hosted training ran.

The diagnostic in probe.jsonl compares the full retry report with only the causal evidence. All three adapters chose protocol four times with the full report. Removing the issue, failed edit and rank score raised agreement with the selected strategy from one to three cases for each adapter. This comparison is exploratory. Strategy agreement is distinct from independently producing a working patch.

Run verify.py with Python to recheck batch digests, adapter identities, paired predictions, test outcomes and evaluation totals. The 101 local regression tests passed. No app installation or runtime promotion occurred.

| Synthetic checks | Previous | First | Second |
|---|---:|---:|---:|
| Absence | 11 | 12 | 13 |
| Types | 15 | 16 | 15 |
| Trace | 9 | 8 | 10 |
| Lessons | 36 | 36 | 36 |
| Original | 40 | 37 | 40 |
| Concise | 36 | 34 | 33 |
| Boundary | 39 | 35 | 36 |
| Total | 186 | 178 | 183 |

The previous adapter remains the comparison baseline. These are repeated development checks with correlated scenarios.
