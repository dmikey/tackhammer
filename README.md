# Tackhammer

A local SwiftUI coding assistant for Apple Silicon. Chat with a project, find code, preview single-file edits, inspect diffs, and run bounded checks in an offline Apple Virtualization guest.

## Quick start

The portable builder targets Apple Silicon, a current macOS SDK, Xcode command line tools and Homebrew Python 3.12 under /opt/homebrew. Keep the checkout on a local disk. The models require about 2.7 GB in addition to the Python environment.

```sh
git clone https://github.com/dmikey/tackhammer.git
cd tackhammer
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r workbench/requirements.txt
.venv/bin/python setup_models.py
.venv/bin/python workbench/setup_guest.py
.venv/bin/python -m pip install --only-binary=:all: --target .mcp-sdk mcp==2.3.0
./workbench/build.sh
open Tackhammer.app
```

Setup requires the pinned Alpine files. Move the complete app to ~/Applications after building. The portable bundle carries the local interpreter, MLX, checkpoints, adapters, MCP SDK and VM assets. The build is local and unsigned for distribution. The Settings gear controls the worktree destination. The runtime inventory is read-only. About links to the bundled notices and the project repository. See [external tools and sign-in](workbench/MCP.md).

[Public weights](https://huggingface.co/dmikey/tackhammer) · [User guide](workbench/README.md) · [M1 experiments](workbench/M1-STUDY.md) · [SWE-bench Lite pilot](workbench/swe/README.md)

Use **+** to add a file or choose a tool. Instant prioritizes the small model, Low routes automatically and Medium requests the larger model. These are routing preferences. The code and tool paths have their own specialists. Review proposals carefully. Network actions such as browsing and explicit web search leave the device. The host app has your normal macOS file permissions.

Original code is released under Apache 2.0. See [model credits](WEIGHTS.md) for third-party weights. This repository excludes model binaries, local chats, downloaded project snapshots and test fixtures from upstream repositories.

## Offline repair check

After building Tackhammer, prepare the benchmark cache once while online. The preparation step downloads dependencies and pinned upstream source archives. No GitHub or Impulse account is needed.

```sh
.venv/bin/python workbench/swe/prepare.py
```

Then run this command with the network disconnected.

```sh
.venv/bin/python workbench/swe/offline.py
```

The default uses the 0.6B repair specialist. Pass `--fallback` to also use the local 4B model or `--check` to inspect the cache. The runner starts the solver and verification subprocesses under a macOS network-deny profile and tests it before inference. Each run writes its own folder under `workbench/swe/runs/`. The VM has no network device. The desktop app resolves weights offline but explicit web tools still require connectivity.

See [measured M1 results and limits](workbench/swe/OPERATORS.md). This is a selected 11-task Lite experiment. The official Docker harness is separate.

## M1 local decode experiment

Start with `./chat --fast` for the small model or `./chat` for 4B. Both use 8-bit cache compression by default. See [adapter switching](ADAPTERS.md).

See [the second Impulse experiment](V2.md) and [its measured results](RESULTS-V2.md) for precision, cache and draft-length planning. Use `./chat --modes boost` for guarded proposals or `./chat --modes compact` for an 8-bit cache.

Run from this directory on Apple Silicon. The existing .venv and both model directories are local and ignored by Git. To recreate them, use Python 3.12, pip install -r requirements.txt, then use hf download for mlx-community/Qwen3-4B-Instruct-2507-4bit into model and mlx-community/Qwen3-0.6B-4bit into model-fast with --local-dir.

```sh
.venv/bin/python run.py --chat --tokens 512 --modes rule
.venv/bin/python run.py --fast --tokens 120 --modes serial 'Explain recursion.'
.venv/bin/python run.py --modes serial,rule,7 --output repeat.jsonl
.venv/bin/python analyze.py repeat.jsonl
.venv/bin/python -m unittest
```

The chat command keeps weights loaded. Type /clear to reset history and /quit to exit. The demo recomputes the conversation each turn and drops oldest turns beyond 4096 input tokens. No server or remote inference is needed. Startup includes loading weights and compiling kernels. Speed reports start after model loading. Warm benchmarks call a separate warmup and rotate mode order. A token is a tokenizer unit, often only part of a word.

## Method

collect.py measures median wall time over ten synchronized calls per width after three warmups, then records serial greedy generations. lookup.py replays every eligible position, taking the longest suffix match in the last 32 occurrences of its last token. It proposes up to seven known tokens. The gain label equals one plus the number of consecutive correct proposals minus measured relative verification cost. This proxy ignores context-dependent costs, skipped future opportunities and occasional numerical differences in batched decoding. Only the numeric scheduler.csv goes to Impulse.

run.py checks each draft against the target's greedy predictions in one causal pass. It accepts matches up to the first mismatch, emits the target's next token and trims uncommitted KV entries. The rule mode requires a three-token suffix. Mode 7 tries every available proposal. The optional --fuse metal combines gate and up projections with a custom Metal activation, while --fuse mlx uses MLX's activation. The standalone Swift projection test is independent of the decoder. No diffusion weights or consistency distillation are used.

## Local chat and Impulse

Use ./chat for Qwen3 4B or ./chat --fast for Qwen3 0.6B with thinking disabled. Add --modes serial to avoid batch-dependent numerical differences. The optional --fuse metal path can also change logits. The launcher defaults to stream. Use --modes margin for the prior scheduler. For a single prompt, run .venv/bin/python run.py --modes margin --tokens 256 'What makes a rainbow?'

Impulse session e14037ee-2653-4353-ba11-c57d34673162 used numeric dataset de5fbf37-6554-4ca8-a39e-04d29d803f56. Terminal status FAILED. The service reported metrics.json missing from required outputs, even though its artifact API returned both metrics.json and feature_schema.json metadata. The local impulse-*.json files are redacted metadata envelopes. The tree itself has eight unredacted leaves. The schema digest reported by Impulse matches the model digest in the metrics. policy.py interprets that tree locally. The five unittest cases include all eight leaf paths.

The validation MAE was 1.028 vs 1.160. The reported holdout MAE was 1.290 vs 1.441 for 177 decisions on five prompts. The grouped holdout measured estimated savings, not end-to-end speed. Results are execution-reported, not independently certified. Impulse's zero threshold (adaptive) accepts every available draft. Margin uses the same tree with a manually chosen threshold of 0.25 to reject the weakest leaf. This is an exploratory variant. The smaller model reuses the 4B tree without retraining.

To reproduce the paired comparisons, use the following commands. Output files contain token IDs from public synthetic prompts only. Rates exclude prefill and count generated tokens after the first. These are short warm samples on a shared machine. The prompt suite deliberately includes copy and edit tasks and is unsuitable for estimating an average chat session.

```sh
.venv/bin/python run.py --fast --tokens 64 --modes serial,adaptive,margin,rule --rounds 2 --output small-repeat.jsonl
.venv/bin/python run.py --tokens 64 --modes serial,adaptive,margin,rule --output large-repeat.jsonl
.venv/bin/python analyze.py small-repeat.jsonl large-repeat.jsonl
```

See the [Python repair results](workbench/swe/OPERATORS.md) for the M1 comparison and reproduction steps.
