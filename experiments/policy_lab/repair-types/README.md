# Type reasoning and Matplotlib verification

Two local Qwen3 0.6B LoRA refinements used Astra Medium's 60 synthetic training reports, an independent development set and a new 30-report check. The first round mixed in older training examples, for 240 rows and 60 updates. The second started from those weights, emphasizing reflected operators, typed identities and who owns a conversion, with 160 rows and 40 updates. The base weights remain unchanged.

| Evaluation | Prior | Round 1 | Round 2 |
|---|---:|---:|---:|
| New type cases | 14/30 | 15/30 | 15/30 |
| Multi-step traces | 5/20 | 8/20 | 9/20 |
| Earlier contrastive | 36/40 | 36/40 | 36/40 |
| Original | 38/40 | 39/40 | 40/40 |
| Concise | 34/40 | 35/40 | 36/40 |
| Boundary | 39/40 | 37/40 | 39/40 |
| Prior five suites | 152/180 | 155/180 | 160/180 |
| Combined | 166/210 | 170/210 | 175/210 |
| Protocol subset | 26/34 | 27/34 | 29/34 |

These are development results. The second iteration followed inspection of the first round's errors. Correlated scenario templates and repeated evaluation limit generalization. The winning dispatch adapter remains experimental. It correctly recognized only 3 of 6 protocol examples on the new type suite. compare.log and dispatch-eval.log contain full confusion counts.

Impulse session 57476eab-5d8d-4c4b-bded-e2e1fc7d809b compared word and character classifiers on 140 synthetic training reports. Character features scored 0.3715 validation macro-F1 versus 0.3603 for words and 0.0752 for the baseline. Mixed operands were a weak slice. Impulse did not independently score Qwen. The diagnostic and remote artifact IDs are in impulse.json.

The candidate reproduced the three earlier edits byte for byte. The local source analyzer proposes edits and the adapter provides advice and can abstain. The gains in the synthetic checks do not establish a higher SWE-bench score. See replay.json for sealed evidence. The grading runs used the frozen patches, and the winning adapter's predictions were independently regenerated and compared. No model was promoted.

## Final strict Matplotlib runs

Both unchanged submissions passed using the same offline Linux ARM guest. The guest pins FreeType 2.6.1, ContourPy 1.0.1, Pillow 9.4.0 and Ghostscript 9.56.1 with the legacy PDF interpreter. Cairo and pandas are installed. The verifier resolves a truncated parameter ID only if its first whitespace-delimited token matches a unique node and the full ID is not separately required. Ambiguity remains uncredited. The image tolerances, test sources and strict completion criteria were unchanged.

| Receipt folder | Original target | Patched target | Required checks preserved | Collected | Patched exit |
|---|---|---|---:|---:|---:|
| third9.5RhsPI | Visibility failed | Passed | 862 | 927 | 0 |
| b10.cOc9K5 | DPI failed | Passed | 104 | 112 | 0 |

The collected count can include skips. The two target outcomes and all required preservation checks were verified explicitly. The local regression suite passed 92 checks. verification.json contains SHA-256 fingerprints. This was a targeted replay with no new full Lite score.
