# Tackhammer trivia and current events

This pilot separates clue solving from the evidence needed for recent facts. The local Qwen 3.5 0.8B adapter learns short response formats and rehearses verified fixed outcomes. The evidence index carries dated facts and articles, including reported developments that can change.

## Corpus and evaluation

- The fact cards cover 2024–2026 film and music awards, sports, space, politics, world events, and general trivia. The brief index adds dated reporting and official statements from 2025 and 2026, including NVIDIA coverage.
- Each fact carries its public source, date, category and event identifier. A whole event belongs to one split. Sources in the reference index may be retrieved on the held-out test, but test events are excluded from fine-tuning.
- Sol wrote additional training clues from the supplied fact cards. Astra wrote held-out clues for different events. Clues that contain the target answer are dropped. Examples inherit the checked answer from the source card.
- Ongoing investigations and policy proposals belong in dated briefs with refresh periods. These records preserve attribution and do not count as findings or enacted policy.

## Reproduce locally

Use build.py to create training and evaluation JSONL from facts.tsv. Use teacher_clues.py to append Sol's rehearsal examples from the Bedrock receipt. Use evaluate.py with the 0.8B checkpoint, the candidate adapter, the facts file, Astra's receipt and a path for the measured results. The evaluation compares closed-book answering with hybrid semantic and word retrieval.

Use retrieve.py with a public topic to inspect a packet and its citations. It marks expired briefs for refresh. The packet is local evidence, not a live report. The benchmark and package are experimental and are separate from Tackhammer's installed model selection.

## Pilot results on the M1

The initial 0.8B adapter used four layers at rank eight. The rehearsal pass used 167 training examples. The separate answer-only run used 95 examples with only reply tokens contributing to loss. These are pilot-sized training sets.

On 11 held-out Astra clues, the 0.8B base scored 0 closed-book and 0 with retrieval under exact-response scoring. The rehearsal adapter scored 0 closed-book and 2 with retrieval. The answer-only candidate scored 0 with retrieval. Tackhammer’s existing 4B checkpoint scored 0 closed-book and 10 with a single retrieved excerpt. The missing excerpt in the one remaining case was a retrieval ranking error. The top-three index contained the relevant source for all 11 clues.

The source pack includes 42 fact cards and ten news briefs. It covers selected events through December 19, 2026. It does not claim comprehensive news coverage or certification of a competitive trivia model. No trivia adapter was enabled in the installed app.

The wider context diagnostic scored 8/11 with three candidate excerpts and the general trivia prompt. The focused setup with one excerpt and explicit source instructions remains the better measured configuration. This comparison changes both the prompt and the number of excerpts, so it does not isolate a universal effect of context length.

## December 19 reference routing update

The original pilot results above describe the initial pack. The updated pack contains 60 general cards and 62 programming cards. Sol supplied two reference examples per project language or framework and Astra generated independent questions from the references. Eight uncertain proposed news questions were excluded from scoring. The underlying news records were checked against the issuing organizations. The dates represent dated snapshots or events, not a promise that the linked page is unchanged.

The native chat dispatcher checks eligible questions before general chat. It combines word overlap and the existing local embeddings, keeps explicit years together, and narrows programming questions by the language registry. It discounts a known answer repeated in a trivia clue. That discount is disabled for API questions. With sufficient capacity the 4B model selects between related references or extracts a short answer that must match the source card. The user sees the supporting statement and its source. When memory is limited a close, unambiguous match can display the source directly. Explicitly current questions skip the historical pack and continue through normal routing. This is not a live feed.

From workbench with the app's Python environment and Metal, run

```
PYTHONPATH=. python -B -m trivia.check_reference /path/to/model-q35/4B trivia/questions.json /tmp/reference-results.json
PYTHONPATH=.:..:trivia python -B -m unittest test_local_reference trivia.test_index test_fact_grounding test_runtime_sync test_civic_reference test_public_lookup test_public_research test_retrieval
```

The question keys are zero-based data row numbers. Append new rows without changing their order. The runtime does not bundle questions.json. Scores on this development set measure selection from a supplied index. The index includes the source evidence for every target. The checks do not measure closed-book knowledge, building software, or an unseen benchmark. No new model weights were installed.

For a programming question that lacks a strong direct match under memory pressure, 0.8B must select the top retrieved card and separately confirm that the example answers the requested operation. A failed check returns control to the normal router. This is a model check, not a compiler or a guarantee of factual accuracy.

The 4B development replay combines the last run of each affected input. The two-option programming check corrected earlier extraction errors, but a revised free-form instruction regressed several historical clues. Restoring the focused extraction prompt fixed those. Excluding API names from the trivia echo discount changed one programming input, which was retested separately. The run field in replay-report.json identifies the source receipt for each result.
