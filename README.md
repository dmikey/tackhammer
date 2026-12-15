<div align="center">

<img src="workbench/assets/StudioIcon.png" width="112" height="112" alt="">

# Tackhammer

**Local AI that does big things.**

A free, open-source coding studio for Apple Silicon.<br>
No account. No subscription. No internet needed after setup.

[Get started](#get-started) · [User guide](workbench/README.md) · [Model weights](https://huggingface.co/dmikey/tackhammer) · [Benchmarks](#benchmarks)

</div>

---

## Fix the bug at 35,000 feet.

Open a repo, ask where a bug lives, and follow the answer straight to the source. Attach the file, ask for a fix, and review the diff. You can do all of that with Wi-Fi off.

Tackhammer runs Qwen on your Mac through MLX. The native SwiftUI app puts chat, Git changes, a terminal, and a browser side by side. **Powered by ImpulseAI**, its local routing policies help decide when a small specialist can handle the work and when to call in the bigger model.

## Try it on a real project

| What you want to do | Where to start |
| --- | --- |
| Find your way around an unfamiliar repo | Type `/search where do we retry failed requests?` and open the matching lines. |
| Fix a bug | Attach a source file or notebook cell with **+**, describe the change, then review the patch in **Changes**. |
| Check your work | Run an offline check in a disposable Linux VM, then inspect `/diff` before committing. |
| Try a different approach | Create a detached Git worktree. It shares history with your repo and can live on an external drive. |

Leave the effort control on **Medium** for automatic routing. Pick **Low** for quick replies or **High** for harder questions.

## Get started

You'll need an Apple Silicon Mac, Xcode Command Line Tools, a current macOS SDK, and Homebrew Python 3.12 under `/opt/homebrew`. Keep the checkout on a local disk. Allow about 2.7 GB for the models, plus room for Python, the VM, and the app bundle.

**Download once.** Run these commands while online to fetch the public weights, dependencies, and pinned Alpine Linux files.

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

**Work offline.** Move the complete `Tackhammer.app` to `~/Applications`. The bundle carries Python, MLX, models, adapters, the MCP SDK, and VM assets. This is a local build, unsigned for distribution.

The VM has no network device. The Mac app runs with your usual file permissions. Browsing, web searches, remote MCP connections, and new downloads need a connection and can send data off your Mac. [Read about external tools and sign-in](workbench/MCP.md).

## Benchmarks

**Can a small model fix a real bug on an M1?** In one [SymPy repair](workbench/swe/evidence/verified.json), a generator kept handing callers the same mutable dictionary. The 0.6B specialist proposed copying it at four yield sites. Both failing tests turned green, and all 40 listed regression checks passed.

Here's where the experimental repair harness stands on selected SWE-bench Lite issues. We count a repair only when it passes the targeted upstream checks in the offline VM.

| SymPy experiment | Passed | What we learned |
| --- | ---: | --- |
| [First pass on 11 selected issues](workbench/swe/OPERATORS.md) | **1/11** | Both runs fixed the same bug. The small specialist finished in 19.31 seconds, compared with 73.96 seconds with 4B fallback. |
| [Layered solver on 12 fresh issues](workbench/swe/LAYERS.md) | **0/12** | It proposed one patch. The failing test stayed red. |
| [Development replay after inspecting those 12 issues](workbench/swe/LAYERS.md#structural-repair-replay) | **3/12 → 9/12** | We used the failures to design targeted code transformations. The refined run took 77.6 seconds for prediction and verification. |

The refined replay peaked at **393 MB of MLX allocation** and **726 MB of prediction process memory**. Those measurements overlap and exclude the VM. Timings exclude baseline preparation.

These are local experiments. The replay measures progress on known bugs. The new repair rules live in the experimental solver, and we haven't established an official SWE-bench score.

[Raw replay data](workbench/swe/evidence/refined12.json) · [Remaining failures](workbench/swe/LAYERS.md#structural-repair-replay) · [M1 performance study](workbench/M1-STUDY.md)

<details>
<summary><strong>Run the 11-issue offline repair check</strong></summary>

After building Tackhammer, prepare the benchmark cache once while online. The preparation step downloads dependencies and pinned upstream source archives. No GitHub or Impulse account is needed.

```sh
.venv/bin/python workbench/swe/prepare.py
```

Then run this command with the network disconnected.

```sh
.venv/bin/python workbench/swe/offline.py
```

The default uses the 0.6B repair specialist. Pass `--fallback` to also use the local 4B model or `--check` to inspect the cache. The runner starts the solver and verification subprocesses under a macOS network-deny profile and tests it before inference. Each run writes its own folder under `workbench/swe/runs/`. The VM has no network device. The desktop app resolves weights offline but explicit web tools still require connectivity.

[Full procedure and scoring limits](workbench/swe/OPERATORS.md)

</details>

<details>
<summary><strong>Explore the decoder, Metal kernels, and ImpulseAI experiments</strong></summary>

### Local decoding on M1

Start with `./chat --fast` for the small model or `./chat` for 4B. Both use 8-bit cache compression by default. See [adapter switching](ADAPTERS.md).

See [the second Impulse experiment](V2.md) and [its measured results](RESULTS-V2.md) for precision, cache and draft-length planning. Use `./chat --modes boost` for guarded proposals or `./chat --modes compact` for an 8-bit cache.

Run these commands from the checkout after completing the setup above.

```sh
.venv/bin/python run.py --chat --tokens 512 --modes rule
.venv/bin/python run.py --fast --tokens 120 --modes serial 'Explain recursion.'
.venv/bin/python run.py --modes serial,rule,7 --output repeat.jsonl
.venv/bin/python analyze.py repeat.jsonl
.venv/bin/python -m unittest
```

The chat command keeps weights loaded. Type /clear to reset history and /quit to exit. The demo recomputes the conversation each turn and drops oldest turns beyond 4096 input tokens. No server or remote inference is needed. Startup includes loading weights and compiling kernels. Speed reports start after model loading. Warm benchmarks call a separate warmup and rotate mode order. A token is a tokenizer unit, often only part of a word.

### Method

collect.py measures median wall time over ten synchronized calls per width after three warmups, then records serial greedy generations. lookup.py replays every eligible position, taking the longest suffix match in the last 32 occurrences of its last token. It proposes up to seven known tokens. The gain label equals one plus the number of consecutive correct proposals minus measured relative verification cost. This proxy ignores context-dependent costs, skipped future opportunities and occasional numerical differences in batched decoding. Only the numeric scheduler.csv goes to Impulse.

run.py checks each draft against the target's greedy predictions in one causal pass. It accepts matches up to the first mismatch, emits the target's next token and trims uncommitted KV entries. The rule mode requires a three-token suffix. Mode 7 tries every available proposal. The optional --fuse metal combines gate and up projections with a custom Metal activation, while --fuse mlx uses MLX's activation. The standalone Swift projection test is independent of the decoder. No diffusion weights or consistency distillation are used.

### Local chat and Impulse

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

</details>

## Build a release

[GitHub Actions](https://github.com/dmikey/tackhammer/actions/workflows/mac.yml) compiles the app and VM helper and tests navigation and chat formatting on Apple Silicon. To build a signed copy, a maintainer can choose **Run workflow** on `main`, enter a version such as `0.1.0`, and optionally select **Create a draft GitHub release**.

Review the commit and approve the `release` environment to sign. The workflow checks the Developer ID signature and VM entitlement and produces a signed artifact. Drafts stay unpublished until a maintainer tests and publishes them. These builds do not include Apple notarization.

For a split release, download every part and `SHA256SUMS` into a new folder. In that folder, run the following before opening the app.

```sh
shasum -a 256 -c SHA256SUMS && cat Tackhammer-*.zip.part-* > Tackhammer.zip
```

## Open source

Tackhammer's original code is licensed under [Apache 2.0](LICENSE). [Model credits](WEIGHTS.md) cover third-party weights. The app's **About** window includes bundled notices. Model binaries, local chats, downloaded project snapshots, and upstream test fixtures stay out of the repository.

<div align="center">

**Download once. Work offline. Build big things.**

</div>
