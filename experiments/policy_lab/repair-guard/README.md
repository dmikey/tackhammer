# Repair routing on Qwen3 0.6B

The packaged experimental router scored 190/230 on the repeated development set and 14/20 on the separate, previously seen checks. The prior dispatch adapter scored 186 and 12 respectively. No production installation, model promotion or complete Lite run was performed.

| Candidate | Main | Separate |
|---|---:|---:|
| Prior | 186 | 12 |
| Guard LoRA | 181 | 14 |
| Paired rehearsal LoRA | 181 | 13 |
| Guard LoRA plus five-output residual | 190 | 14 |

The main results by suite were 13/20 for absence, 19/30 for types, 11/20 for traces, 36/40 for earlier lessons, 40/40 for original reports, 36/40 for concise reports and 35/40 for boundary checks. The previous adapter scored 39/40 on boundaries. The abstain label fell from 48/58 to 47/58 across the main set. Further independent validation is needed.

Astra Medium wrote 48 synthetic training reports and 16 development reports to distinguish missing local checks, helper faults, inconsistent sibling paths and insufficient evidence. The two LoRA rounds used 80 and 128 rows including rehearsal. The additive rank-five update maps the final 1,024-dimensional hidden state to five strategy logits. It was fitted on 416 training rows, with regularization and strength selected on 100 development rows. The five labels have distinct first tokens. The head bypasses free generation for this closed set. combined/repair_head.npz adds 25,488 bytes. All 250 predictions were replayed through feedback_repair.classify and matched the saved head evaluation. The base weights were unchanged. Impulse's connector and public endpoint returned 503 during maintenance, so training ran locally and the existing offline Impulse ranker remained available.

## Three known failures

| Task | Outcome | Passing checks preserved |
|---|---|---:|
| scikit-learn 13241 | Verified common eigenvector sign convention | 54 |
| SymPy 15345 | Verified after guided retry through a shared printer base | 8 |
| SymPy 14817 | Target passed. Standard suite failed on pre-existing parser errors. Compatibility replay passed. | 111 |

The printer fallback first addressed one function. The failing assertion then prompted a search for a shared parent with sibling applications. The matrix printer initially produced no edit because Qwen abstained. A more specific observation included the actual faulty expression. The compatibility replay replaced legacy AST representations of False with ast.Constant in the archived parser on both sides. This was separate from the candidate, with no changes to tests or scoring. Only the first two count as standard verified results.

Each candidate batch was sealed before grading. The earlier adapter with the revised search generated the same final diffs as the combined router. Each had a single available edit. Grading was reused for identical diffs. These are gains in localization and candidate generation on known tasks. They do not establish a LoRA-specific gain in solved repositories. The solver uses structural source patterns designed with the issues in view. No benchmark cases were used as training reports.

Run verify.py using Python with NumPy to audit batch seals, model fingerprints, byte-identical patch comparisons, target and preservation checks and the routing scores in verification.json. The regression log records 112 passing tests.
