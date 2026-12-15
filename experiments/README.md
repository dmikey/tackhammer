# Local decoding on M1

Start with `./chat --fast` for the small model or `./chat` for 4B. Both use 8-bit cache compression by default. See [adapter switching](../docs/ADAPTERS.md).

See [the second Impulse experiment](../docs/V2.md) and [its measured results](../docs/RESULTS-V2.md) for precision, cache and draft-length planning. Use `./chat --modes boost` for guarded proposals or `./chat --modes compact` for an 8-bit cache.

Run these commands from the checkout after completing the setup above.

```sh
.venv/bin/python run.py --chat --tokens 512 --modes rule
.venv/bin/python run.py --fast --tokens 120 --modes serial 'Explain recursion.'
.venv/bin/python run.py --modes serial,rule,7 --output repeat.jsonl
.venv/bin/python -m experiments.analyze repeat.jsonl
.venv/bin/python -m unittest
```

The chat command keeps weights loaded. Type /clear to reset history and /quit to exit. The demo recomputes the conversation each turn and drops oldest turns beyond 4096 input tokens. No server or remote inference is needed. Startup includes loading weights and compiling kernels. Speed reports start after model loading. Warm benchmarks call a separate warmup and rotate mode order. A token is a tokenizer unit, often only part of a word.

## Method

collect.py measures median wall time over ten synchronized calls per width after three warmups, then records serial greedy generations. lookup.py replays every eligible position, taking the longest suffix match in the last 32 occurrences of its last token. It proposes up to seven known tokens. The gain label equals one plus the number of consecutive correct proposals minus measured relative verification cost. This proxy ignores context-dependent costs, skipped future opportunities and occasional numerical differences in batched decoding. Only the numeric experiments/data/scheduler.csv goes to Impulse.

run.py checks each draft against the target's greedy predictions in one causal pass. It accepts matches up to the first mismatch, emits the target's next token and trims uncommitted KV entries. The rule mode requires a three-token suffix. Mode 7 tries every available proposal. The optional --fuse metal combines gate and up projections with a custom Metal activation, while --fuse mlx uses MLX's activation. The standalone Swift projection test is independent of the decoder. No diffusion weights or consistency distillation are used.

## Local chat and Impulse

Use ./chat for Qwen3 4B or ./chat --fast for Qwen3 0.6B with thinking disabled. Add --modes serial to avoid batch-dependent numerical differences. The optional --fuse metal path can also change logits. The launcher defaults to stream. Use --modes margin for the prior scheduler. For a single prompt, run .venv/bin/python run.py --modes margin --tokens 256 'What makes a rainbow?'

Impulse session e14037ee-2653-4353-ba11-c57d34673162 used numeric dataset de5fbf37-6554-4ca8-a39e-04d29d803f56. Terminal status FAILED. The service reported metrics.json missing from required outputs, even though its artifact API returned both metrics.json and feature_schema.json metadata. The local experiments/data/impulse-metrics.json and inference/impulse-schema.json files are redacted metadata envelopes. The tree itself has eight unredacted leaves. The schema digest reported by Impulse matches the model digest in the metrics. policy.py interprets that tree locally. The five unittest cases include all eight leaf paths.

The validation MAE was 1.028 vs 1.160. The reported holdout MAE was 1.290 vs 1.441 for 177 decisions on five prompts. The grouped holdout measured estimated savings, not end-to-end speed. Results are execution-reported, not independently certified. Impulse's zero threshold (adaptive) accepts every available draft. Margin uses the same tree with a manually chosen threshold of 0.25 to reject the weakest leaf. This is an exploratory variant. The smaller model reuses the 4B tree without retraining.

To reproduce the paired comparisons, use the following commands. Output files contain token IDs from public synthetic prompts only. Rates exclude prefill and count generated tokens after the first. These are short warm samples on a shared machine. The prompt suite deliberately includes copy and edit tasks and is unsuitable for estimating an average chat session.

```sh
.venv/bin/python run.py --fast --tokens 64 --modes serial,adaptive,margin,rule --rounds 2 --output small-repeat.jsonl
.venv/bin/python run.py --tokens 64 --modes serial,adaptive,margin,rule --output large-repeat.jsonl
.venv/bin/python -m experiments.analyze small-repeat.jsonl large-repeat.jsonl
```

See the [Python repair results](../workbench/swe/OPERATORS.md) for the M1 comparison and reproduction steps.
