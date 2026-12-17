# Qwen3 repair routing and SWE development checks

This is a development experiment on previously inspected cases. No packaged default has changed. The 40 boundary checks are part of the 230 and repeat eight evidence variants across five contexts. No test report or grading patch was added to training. The 268 normalized training observations and 179 distinct evaluation observations have no exact overlap. A 16-case probe contains four further scenarios, each with two attempts and two evidence states.

| Qwen3 0.6B candidate | Main | Boundaries | Separate | Probe |
|---|---:|---:|---:|---:|
| Previous consensus | 196/230 | 39/40 | 12/20 | — |
| Refreshed LoRA alone with consensus heads | 194/230 | 38/40 | 14/20 | — |
| Previous with observation classifier | 197/230 | 40/40 | 12/20 | 13/16 |
| Refreshed with observation classifier | 196/230 | 40/40 | 14/20 | 13/16 |

The earlier weights plus the observation check give the best main score. The refresh favors the separate suite. The target depends on the classifier, not the new weights alone. The boundary suite was used for diagnosis, so the scores cannot estimate unseen performance.

## Reproduction

Use the bundled MLX Python with workbench/swe, workbench, runtime and runtime/MCP on PYTHONPATH. From this directory use train_focus.py with the runtime path, a new output directory and --refine ../repair-consensus --repair --observations. This warm start trains 589,824 parameters for 36 four-example steps. Copy the previous repair_head.npz into the candidate. Preserve existing outputs.

evidence_dataset.py emits the synthetic text table. ImpulseAI session 1c5032a3-dcae-4a6d-9e7b-784b535e2bae exported classifier.json but reported a failed contract, citing missing metrics.json. Treat the exported model as experimental. No independent certification or online inference. The observed label is a proxy for insufficient information, not a patch outcome.

observation_eval.py collects the previous adapter's development predictions. observation_gate.py packages the classifier with a candidate and picks a guard threshold on the 204 development rows, preferring specificity then recall. This produced 0.45. Other decisions use the export's threshold. The check may only change a prediction to abstain. clean_eval.py runs each package in compact mode with the full Qwen3 base.

remaining_batches.py selects the originally failed predictions, excluding verified repairs from the feedback and threshold manifests. It runs in groups of three. Later historical records already verified 12 of the 18. replay contains the initial refresh, retry28 the additional peer conversion proposal, and final the refreshed LoRA plus observation classifier. verify_observation.py checks seals, adapter and classifier hashes and reconciles receipts on matching source manifest, instance and exact patch. Only passing targets with zero exit status and intact preservation checks count. Tests run in the offline VM.

SymPy 18057 used a peer method's imported conversion helper. Qwen recommended protocol while the source search found one eligible sibling transformation. Do not attribute this repair to LoRA alone.
