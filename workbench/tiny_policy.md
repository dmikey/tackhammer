# Local conversation policy and independent draft review

Experimental. The installed app and the main workbench engine are unchanged. The native test copy applies tiny_policy.patch to workbench/engine.py and includes tiny_policy.py, tiny_policy.npz, tiny_policy_verify.py, tiny_policy_recall.py, tiny_invites.json, tiny_experts.py, tiny_experts.npz and tiny_relation.py alongside it. Apply tiny_policy_focus.patch for the reference lookup changes. The patch can be checked from workbench with `git apply --check tiny_policy.patch`. Keep the experimental build isolated until complete conversations consistently improve.

## Same-build native replay

The signed 4B diagnostic build passed 69/69 turns offline and 69/69 on internet-enabled Auto. See tiny_p5_results.json. All 46 launches produced transcripts and no process samples were missed. The maximum sum of process high-water readings was 3,356,577,632 bytes. The synthetic regression set is known to development. It measures structural constraints and selected answers, not general fluency. A duplicated example in a queue explanation and stiff invitation phrasing both passed.

A subsequent fresh test found a schedule question was answered as a dictionary definition. The resulting user-sourced schedule check matched none of the 138 benchmark inputs in a separate replay. The full benchmark was not repeated after that correction or the subsequent concurrent engine integration. See tiny_fresh_followups.json for 17 fresh turns per mode after the fix and a separate offline recheck using the integrated release. The installed build used automatic model selection and the isolated Auto build pinned 4B. Personal recall was off. The integrated build added “this” to some weekdays, which can imply a week that the user did not specify. The workspace now contains the engine hooks, so do not apply the historical patch twice.

## Earlier isolated evaluation

The separate expert classifier scored 120/120 on a development set after iteration. It accepted 112 and deferred eight. On 200 held-out teacher examples it chose 173 correctly and accepted 158 correct choices out of 173 accepted. Retrieval changed neither top-choice score. The main gap was explaining earlier choices. See tiny_p2_scores.json. These numbers measure routing only.

The native replay used a 4B test build with personal recall off and Auto approvals. Each mode ran the same 23 three-turn threads in separate launches on a 16 GiB Mac. The offline mode passed 60/69 turns and 18/23 whole threads. Internet-enabled Auto passed 53/69 and 16/23. Per-process high-water sums peaked at 3,360,280,608 bytes. This measures the diagnostic process tree. It does not establish total machine memory needs or performance on 8 GB devices. See tiny_native_results.json.

A second build retried the seven threads that failed in either mode. All 42 turns passed the original mechanical checks. Manual review still found a possessive substitution passed as a personal rewrite and a weekday used as a location. Other word-count-constrained rewrites sounded awkward. This is a focused rerun, not a complete suite score. See tiny_repair_results.json.

The follow-up revision distinguishes explicit quotation from project facts. Only user declarations in the last 12 turns can create supported project links. Unrecognized topics and tool boundaries cut off the chain. The resolver can compare stated owners and traverse one named dependency. It cannot establish that a declaration remains true outside the conversation. The editor can bridge a narrow set of questions about the draft, excludes rejected copy, and checks direct address and formal diction in short dated invitations. These are English heuristics. Other follow-ups can still reach the model without a deterministic check.

The native follow-up run (tiny_follow_results.json) preserved a distinct personal and formal invitation in both modes. The offline rehearsal launch returned no turns and the initial ownership setup invented a franchise. After limiting bare ownership and dependency statements to scoped acknowledgments, tiny_confirm_results.json records six complete replays. Both modes preserved time across an intervening question and schedule change, followed a dependency to its owner, and compared the owners of two projects. The relationship answers were computed by the harness. Personal memory was off. One process sample was missing in a short offline comparison. The stricter location check was unit tested. Native builds predate a patch rebase to leave the main workbench draft contract first in line. The rebased patch passed 271 targeted checks across separate processes after the app exited. Two Automatic checkpoint assertions varied during concurrent native runs. No full replay of the rebased patch has been made.

## Earlier development notes

## What runs locally

The three classifier outputs predict context dependence, revision and explanation. They share static vectors and a 32-unit hidden layer. Grammar indicators and question similarity supplement prompt vectors. Scores are uncalibrated. Low-confidence decisions abstain. The weights file is 38,720 bytes. The policy never grants access, dispatches tools or edits stored conversations.

The text checker reconstructs a bounded writing request from consecutive user turns. It checks recognized weekday, time, location, required and excluded phrases, topical words, word, line and sentence counts, and repetitions independently of Qwen. It can preserve an exact span while Qwen generates short copy. For an isolated schedule change it first checks a substitution against the whole brief. Other retries receive feedback and use a limited number of drafting calls. If none pass, the app reports the unmet constraints. Factual retries use a separate path for a subset of repeated short questions and cannot perform another tool call.

The checks are partial. The parser covers short English drafts with explicit constraints. It cannot certify semantic accuracy, tone, factuality, or all relationships. Whitespace and hyphenation conventions affect word counts. Exact wording checks are case insensitive. The previous generic retry helper remains available for comparison but the new patch uses independent verification.

## Reproducing the tests

Use the Tackhammer Python environment from workbench. Run tiny_policy_train.py with an existing scratch directory for a reproducible candidate. The default script also exports the synthetic numeric decisions table. It reads neither classifier probe file. The 26,023 training rows are generated permutations. Performance on 320 development cases is a diagnostic only.

Run tiny_policy_check.py for the original 40 probes, tiny_policy_fresh.py for the second 40, and unittest for test_tiny_policy_verify. The original probes were inspected during development. The second set was written after the weights were frozen. Both are small, hand-authored English classification tests with a fixed previous message. Neither measures answer quality. The original joint score rose from 30 to 40. The second set scored 37 initially and 40 after inspecting failures and retraining. Treat both as development regressions. A third set with varied previous turns (tiny_policy_transfer.py) scored 39/40 after freezing weights. After expanding the training grammar for speech and recall, the third set scored 40/40. A fourth set (tiny_unseen.py) scored 40/40 on first evaluation. These probes test head decisions at 0.5. Actual guidance uses higher thresholds. Timing measurements in the verification report cover policy inference, excluding generation and any extra prompt encoding.

Native QA runs use a temporary history, automatic model selection, no project, no personal recall and Auto approvals. Test code calls the ordinary native send path and records results. Offline and internet-enabled Auto are separate launches. Auto being enabled does not mean a live source was used. The Mac has 16 GiB of unified memory. No physical 8 GiB test or controlled end-to-end latency comparison has been made.

The older tiny_policy_results.json is a historical baseline. The verification report records the new results. No additional cloud experiment was started.

## App evaluation

The 36-turn replay used the same six conversations in each mode, including two new conversations and four regressions. Mechanical checks passed on 11/12 writing and 6/6 geography replies offline and 10/12 writing and 6/6 geography replies on Auto. The final correction to preservation clauses was then tested on a smaller run, so these are not scores for the final patch. See tiny_policy_verification.json for individual turns, failures and changes between builds.

Quality is still a release blocker. Some mechanically valid responses repeated a noun in adjacent phrases or introduced unsupported promotional details. An instruction to change tone can be satisfied superficially or result in no verified draft. The checks catch repeated sentences and five-word spans, not every kind of semantic repetition. The two geography conversations are narrow examples of short factual follow-ups. Do not infer broad factual accuracy from these checks.

For the selected local suite, run the following from workbench with the app's environment.

```sh
python -B -m unittest tiny_policy_check test_tiny_policy_verify test_tiny_policy_recall test_dialogue_review test_conversation_plan test_conversation_state test_context_continuity test_retrieval
```

## Earlier paired diagnostic

See tiny_policy_comparison.json for the three newer conversations. The native diagnostic overrides preferredEngine, so the 4B comparison used a second isolated executable with the QA entry point selecting 4B. The prompts were reused after finding unsupported venue and repeated place claims. Compare actual routes, including encyclopedia bypasses. Treat changes in sampled copy as qualitative. Never derive a general expert-selection policy from this sample.

The native replay preceded tiny_policy_focus.patch. Apply that patch separately to narrow single-fact reference outputs. An added unrelated ranking in the local index was incorrect even though the requested city matched. The patched lookup was tested directly on the local index. It suppresses a narrow form of extra ranking statement and does not update the index. The prior-value extractor in tiny_policy_recall.py was in shadow mode in this earlier run. It considers a single turn and speaker, abstains on ambiguous evidence and never supplies authority to act.

The 4B weights on disk are 3,034,300,695 bytes. A fully resident copy at that size with all other target allowances (1.83 GB) would require 4.864 GB decimal, before accounting for any overlap. Sampled RSS is insufficient to prove the 4.33 GB goal on unified memory. The test host has 16 GiB. No changes to quantization, cache size or installed app.

## Bedrock training and 4B diagnostic

Two direct model calls supplied synthetic labels. Each of 24 conversational contexts has five alternative next messages, one per response strategy. The resulting data in tiny_teacher.json contains 60 examples per teacher. Only generic synthetic generation instructions were sent. No local conversations were sent to Bedrock. The teacher examples predict which guidance to apply. They do not establish that an adapter improves completions.

Train the base routing model first. For reproducibility copy the generated tiny_policy.npz beside tiny_policy.py before running tiny_experts_train.py. Run tiny_experts_audit.py to reproduce the grouped evaluation. Each fold holds out complete situations, including all five alternative messages. The selector fits a regularized linear model, retrieves four nearest prior examples drawn from correctly classified out-of-fold rows and estimates risk with logistic regression trained on held-out errors within the training partition. Only vectors and numeric labels are stored in the deployed prototype. Personal conversations never enter the bank. It cannot learn from live use yet. The error predictor estimates disagreement with the label, not truth or eventual execution failure.

The three folds scored 30, 34 and 32 of 40. Risk and margin filtering accepted 72 decisions, including 67 correct. Retrieval did not change top-1 accuracy across the folds. The 98-example deployment bank therefore remains experimental. Model selection uses the older high-confidence heads first. Expert advice can influence a fallback when the initial decision abstains. No adapter weight or browser permissions are changed. For targeted prior-value questions, the runtime consults the preceding speaker directly. For reverse lookups the local encyclopedia must uniquely support the answer. The logistics check is limited to short questions about recent dated notices. Other situations still rely on generation.

The isolated Swift QA executable selects 4B and exercises the native composer. Personal recall and idle suggestions are disabled. The offline switch varies between launches, approval mode stays Auto. The measurement probes macOS process physical footprint about every 120 ms plus process-list overhead. A second metric sums per-process lifetime high-water marks of observed PIDs. This can overcount disjoint peaks. Short-lived helpers can escape observation. The 4,330,000,000 byte guard terminates a test on observed excess. It does not enforce an OS memory limit. These short sequential runs on 16 GiB hardware cannot establish memory use on long contexts or on an 8 GiB Mac.
