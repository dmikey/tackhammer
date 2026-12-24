# Research readiness and browser checks

The release uses the existing local model and embeddings. The new weights are experimental and have no permission to choose tools or authorize actions.

## Reproduction

Run research_augment.py with an output directory, Qwen 3.5 0.8B checkpoint, the balanced research_head.py feature directory, and research_examples/{sol,astra,sol2,astra2}.json in that order. The last item in each six-example class is reserved for validation. Run research_transfer.py with the output directory and checkpoint. No diagnostic or transfer examples go into fitting. These are repeated development checks.

| Adapter | Decision diagnostic | Transfer decisions | Complete transfer paths |
| --- | --- | --- | --- |
| Earlier balanced head | 35/60 | 15/20 | 1/4 |
| Two teacher batches, fivefold weight | 33/60 | 10/20 | 1/4 |
| Two batches, twofold weight and mixed validation | 39/60 | 14/20 | 0/4 |
| Four batches, twofold weight and mixed validation | 40/60 | 13/20 | 1/4 |

The four-batch head reached 29/40 on teacher validation compared with 19/40 for the earlier head. Failure to read located evidence still blocks complete paths. Do not promote based on diagnostic accuracy.

## ImpulseAI readiness experiment

research_gate.py exports only synthetic training states. The native CPU experiment grouped repeated states by family. At threshold 0.5 the selected TF-IDF classifier returned no positives on validation or holdout. Holdout log loss improved from 0.1397 to 0.0690 but only 3 of 313 items were positive. Validation log loss was worse than baseline (0.4082 vs 0.3963). Scores were execution-reported. Keep the holdout sealed for any threshold selection. Do not deploy.

## Native regression

Run research_native_check.py against the directory with scenarios.json, native.log and fresh snap-i-j.json files from the isolated native chat driver. Use only public scenarios. This checks turn delivery and exact quote matching. Review causal direction, relevance and source agreement separately. A clean transport run does not imply correct answers.

### Native findings

Three two-turn conversations ran on an Apple M1 in an isolated native app using normal chat submission and Auto. The driver supplied each question, with memory, project recall and idle suggestions disabled. No manual approval was supplied. The six turns made eight result clicks and kept the sidebar closed. These were regression reruns after iteration. All three initial answers reported only one verified source.

The bat quotation matched the captured article exactly. The glacier reply identified meltwater, but its next quotation overstated a single cause. The rainbow explanation was incomplete and the follow-up encountered a verification screen. The final change keeps the previously read article available during that interruption. Its recovery test used a simulated page and fixed client, without a live retest. The session did not test signed-in social accounts, outbound communication or unattended live inbox processing.
