# Three local repair retries

Selected development cases, December 16. These results describe assisted iteration on known misses. They cannot be extrapolated to the full benchmark.

| Case | Evidence | Strict local status |
| --- | --- | --- |
| SymPy 24909 | Reproduced the arithmetic failure. All four checks then exited green, including the two preservation targets. | Verified |
| Matplotlib 23314 | Visibility test changed from failed to passed. 689 other passes, 144 skips and 93 failures stayed unchanged. | Blocked |
| Matplotlib 23476 | Device scale restoration test changed from failed to passed. 90 other passes, 14 skips and 7 failures stayed unchanged. | Blocked |

The offline Linux guest used the pinned system FreeType. Several image checks differ from reference images, PDF checks skip and some parameter names do not match the benchmark list. No image thresholds, checks or strict criteria were relaxed. The paired verifier compares the entire collected result map. This does not establish a clean Matplotlib suite or a native Mac rendering result.

## What produced the edits

Astra Medium authored 80 synthetic training, 10 development and 20 distinct test reports. A local Qwen3 0.6B LoRA predicts a repair strategy. Source analysis constructs the edit and an abstention blocks it. Advice can differ from the single supported source edit. The model did not independently author the patches.

* Multiplication discarded a mixed operand at an identity shortcut. The first retry narrowed the type condition. Returning the computed value preserved the numeric domain. The next assertion exposed the same identity issue in division. The final edit handles both. The prior specialist abstained, the first candidate chose protocol and the second chose guard. Both candidates allowed identical edits.
* An override performed work before the parent checked visibility. Two ancestors supported the same guard, so identical suggestions were collapsed. The scale repair followed the saved attribute into the initializer that reapplied scaling. All three adapters allowed identical edits on both cases.

## Adapter selection

| Strategy checks | Prior | 40 updates | 80 updates with more rehearsal |
| --- | ---: | ---: | ---: |
| Astra traces | 5/20 | 11/20 | 7/20 |
| Earlier contrastive | 36/40 | 28/40 | 36/40 |
| Original | 38/40 | 39/40 | 40/40 |
| Concise | 34/40 | 29/40 | 33/40 |
| Boundary | 39/40 | 30/40 | 35/40 |
| Total | 152/180 | 137/180 | 151/180 |

Each run started from the prior repair-lessons adapter. The second increased rehearsal and lowered the learning rate. These are repeated development checks with correlated templates. Keep the prior general adapter. No installation or deployment occurred.

## Impulse and receipts

The first three-row descriptive run ended without artifacts. A new run with the synthetic training reports attached trained a word TF-IDF logistic regression. Its validation macro-F1 was 0.6544 against 0.0711. Protocol recall was 0.125 on 16 reports. The first LoRA correctly identified four of four new protocol test reports, while the second missed all four. Keep protocol recognition separate in the next comparison. The two evaluations have different splits and metrics. No independent Impulse test score or deployment was obtained.

See impulse.json for session and artifact IDs, including validation predictions, metrics, schema and model files. audit.json compares adapter decisions and sealed patch digests. The final receipts are in third34, third9 and b10. The comparison files are supplemental. tests.log records 89 regression checks.
