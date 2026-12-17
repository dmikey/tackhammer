# Offline repair experiments

The 300-case run was stopped by request after 270 predictions. The second sweep was cancelled before inference. Neither has a full verified score. These are development measurements in Tackhammer's local Lite harness. Prior exposure, partial runs and baseline environment failures preclude a fresh leaderboard claim.

## Coverage

The earlier run produced 94 patches and 12 verified fixes across 300. In the matched 270 cases, the baseline produced 86 and the revised agent 121. Of 184 previously unpatched, 37 gained a patch. Two previously patched cases lost theirs. One existing patch changed. The revised run activated adapters on 161 cases including 152 implementation calls. Its one joint attempt did not submit. An independent temporary two-module increment defect failed in the VM before editing and passed after Qwen edited both files. Four new candidates sampled in manifest order yielded three failures and one blocked baseline.

## Development experiments

The Impulse localization experiment on synthetic features did not satisfy its artifact contract. Its candidate tree is archived for diagnosis only. On a fresh synthetic function-prior check, the incumbent scored 132/150, candidate 125, stronger source features 136 with either the incumbent or candidate. The replay retained the incumbent. Impulse's second experiment could not confirm pre-selection feature availability. No Impulse deployment or runtime network dependency was added.

The GPT-6.3 Astra Medium teacher authored separate synthetic reports. The 0.6B Qwen3 focus LoRA routes the next investigation. Qwen3.5 4B still generates recovery edits. The teacher weights were evaluated separately from the 270 predictions. The local adapter under astra-focus/adapter is a development artifact, ignored by Git. Rebuild using train_focus.py against the original runtime. eval_focus.py measures loaded projection bytes and records individual timings. Training used 480 reports, 120 updates, 590k trainable parameters. Test scores below measure a four-way decision, not successful repairs. Latencies overlapped the original sweep.

| Focus adapter | Development | Held out | Loaded factors |
| --- | --- | --- | --- |
| Original | 24/64 | 27/64 | 1.125 MiB |
| Teacher | 41/64 | 44/64 | 1.125 MiB |
| 75% teacher with 25% original | 43/64 | 42/64 | 2.25 MiB |

## Short iterations

Run sprint.py predict then check with the prior, current and fresh output directories. Each batch uses a separate seal. Use --stalls to replay failed regions, --audit to check already generated candidates. The default stops after four consecutive attempts without a changed nonempty candidate. The current case order is a repeatable diagnostic sample, not a random estimate.

A teacher replay stopped after four cases with no new candidate. One lost patch failed verification. A separate block retry on five stalled sites generated four candidates, three failures and one blocked baseline. Exact excerpt matching and unreachable-code rejection then produced no patch on three consecutive stalls. No adapter was promoted. The short runs reuse development cases and must not be aggregated with the 270 predictions.

## Harder teacher curriculum and targeted turns

A second pass used 120 new reports with shared opening symptoms and distinct follow-up evidence plus 120 balanced rehearsal examples. It resumed the teacher adapter at half the learning rate for 80 updates. On 32 independently authored difficult reports, original, teacher and refined scored 9, 16 and 23 respectively. Each used 1,179,648 bytes for loaded factors. The new score is a routing metric on a different evaluation set. The refined adapter has not been installed. Use train_focus.py --refine with the first adapter, then eval_focus.py hard --prior with that same first adapter.

A diagnosis turn on three stalls found one related caller and no patches. It is now limited to cases with a unique supported link. A fresh three-case replay with refined weights found two regions without editable statements and one caller, zero patches. Expanding localization past documentation found executable statements in both missed regions. One yielded a patch. The offline baseline could not collect tests, with a prior receipt showing a test utility import error. No verified win in these small samples. Full sweeps stayed stopped. Combined regression tests passed 65/65.
