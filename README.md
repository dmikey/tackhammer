<div align="center">

<img src="workbench/assets/StudioIcon.png" width="112" height="112" alt="">

# Tackhammer

**Open-source alternative to OpenAI Codex**

A free, local AI coding studio for Apple Silicon.<br>
Designed for Macs with **8 GB of memory**, including the **MacBook Neo**.

**Subagents** · **[Scheduled Tasks](#scheduled-follow-ups)** · **Integrated Web Browser**

Search your code, draft a fix, and review the diff right on your Mac.<br>
No account. No subscription. No internet needed after setup.

**[Download for Apple Silicon ↓](#download-for-apple-silicon)** · v0.1.1 · 2.7 GB

[Build from source](#build-from-source) · [User guide](workbench/README.md) · [Model weights](https://huggingface.co/dmikey/tackhammer) · [Benchmarks](#benchmarks)

</div>

---

## Fix the bug at 35,000 feet.

Open a repo, ask where a bug lives, and follow the answer straight to the source. Attach the file, ask for a fix, and review the diff. You can do all of that with Wi-Fi off.

Tackhammer runs Qwen on your Mac through MLX. The native SwiftUI app puts chat, Git changes, a terminal, and a browser side by side. **Powered by ImpulseAI**, its local routing policies help decide when a small specialist can handle the work and when to call in the bigger model.

The current source build runs Implementation, Tests and Review sequentially on one shared Qwen3 0.6B chat LoRA. It then switches to the main answer model when needed. Qwen3 4B has separate adapters for focused web edits and tool selection. [See how routing works](workbench/README.md#web-specialist).

**Model downloads**. The starter build includes Qwen3 0.6B for Lite. With internet access enabled, Tackhammer fetches Qwen3.5 0.8B, 2B and 4B in that order, then Qwen3 4B for compatible specialists. Pause or resume from Settings → Runtime. Inference stays on your Mac. Heavy requests 4B for ordinary chat and may pause under memory pressure. Medium chooses among the available models.

The signed manifest pins the files and 16 MiB chunks. Up to three chunks download at once. Downloads resume in `~/Library/Application Support/Tackhammer/Models`. A pack becomes available after verification. For offline use from first launch, build the full app from source. Setup includes all three [pinned Qwen3.5 sizes](coding-model.example.json) by default. To reuse local weights, set `TACKHAMMER_Q35_DIR` to a folder containing `0.8B`, `2B` and `4B` subdirectories.

The hybrid model uses native MLX prefill in 128-token chunks. Switching bases clears the previous model and prompt cache. The Lite benchmark defaults stay unchanged. Pass `--medium` to both `lite300.py predict` and `check` to select the same mini-SWE policy as Studio. This freezes both Qwen3.5 checkpoints and the Qwen3 0.6B specialist dependencies. Use a fresh output folder for each configuration.

## Try it on a real project

| What you want to do | Where to start |
| --- | --- |
| Find your way around an unfamiliar repo | Type `/search where do we retry failed requests?` and open the matching lines. |
| Start in an empty folder | Ask “Create a Node.js app that says hello world”, then “Run it”. Console starters also support Python, Rust, Go and Elixir. |
| Fix a bug | Attach a source file or notebook cell with **+**, describe the change, then review the patch in **Changes**. |
| Check your work | Run an offline check in a disposable Linux VM, then inspect `/diff` before committing. |
| Try a different approach | Create a detached Git worktree. It shares history with your repo and can live on an external drive. |

Use **⇧⌘F** in the sidebar to search sessions. Ask “Can you build this project?” with a project folder selected. The first build for each language needs a connection to cache its toolchain. For later builds with locally available dependencies, turn on **Offline** in the permissions menu. [Project actions and permissions](workbench/README.md#project-actions) explains what Auto can run.

In 0.1.1, leave the effort control on **Medium** for automatic routing. Pick **Low** for quick replies or **High** for harder questions.

### Working beside chat

Use **+** in the right pane to open Side chat, Terminal, Page or Files. Pages save with the chat. Reopen them from the launcher or enter a URL there to browse. The activity menu above chat groups changes, related chats, subagents and sources. A small ring marks the active session while it works.

**Settings → Accessibility** adjusts text size, line spacing and weight with a live preview.

### Browser and local tool selection

In a main chat, try “Could you bring up example.org?” The local model can choose to open a site named in the message or work with a visible page. WebKit checks the address and asks before navigating. Offline Mode closes open web pages. The model runs on the Mac, but visiting an external website requires a network connection.

Open pages can stay active when you switch chats. Click the speaker beside a session or use the audio menu beside New chat to pause and resume its media. The indicator reflects WebKit playback, which can include silent media.

For unresolved project questions in Automatic or 4B mode, the model can select a read-only Git status, diff, history or file listing. Existing project workflows handle build, test and edit requests first.

### Scheduled follow-ups

**New in 0.1.1** · Schedule recurring tasks in the chat where you want the results.

Open **Scheduled** in the sidebar (⇧⌘J) to search, add, edit, pause or remove recurring tasks. Choose the main chat, follow-up message, interval and optional first run. You can also type “Check the build every 15 minutes” or `/schedule every hour run tests` directly in that chat. Use `/schedule list` to find task IDs, then `/schedule edit ID every 2 hours`, `/schedule pause ID`, `/schedule resume ID` or `/schedule remove ID`.

Tackhammer runs these turns locally while the window is open, using the owning chat’s project and the current approval and network settings. A busy agent waits until free. After sleep or relaunch, each overdue task sends one follow-up and continues on its original cadence. Archiving a chat or detaching its project pauses its tasks. Deleting the chat removes them.

### Bots

Open **Bots** to describe a routine and review its schedule. For a connected report, choose **Review setup**, enable **Internet access**, then select **Add a connected tool**, select a saved server, then choose the tool and review its inputs. For example, you can ask for an hourly team summary and select a team listing tool. Use **Run now** to check the report without moving the next deadline. Replies stay in that bot’s conversation. **Scheduled** also lists recurring bots.

**Bot notifications** in **Bots → Routine and access** applies to all bots. Choose **Finished or needs attention**, **Needs attention only**, or **Off**. Allow notifications in macOS when prompted. Alerts include the bot name and status. Tool results and questions stay in the conversation. Click the alert to open that bot without starting another run. If a bot needs input, use **Review routine** to update its instructions and review permissions before resuming.

**Run scheduled bots after quitting** in **Bots → Routine and access** controls background scheduling for all bots on this Mac. The per-user login agent checks every 30 seconds while you’re signed in, including after you restart and sign back in. Keep Tackhammer installed in the same location. If you move it, turn the setting off and on again. The Mac must be awake. Missed intervals become one run. Results appear in the bot conversation when you return. Ordinary scheduled chat turns still require an open window.

The app and background worker share a run lock. Each due run saves its ID and advances its deadline before starting. A retry keeps that ID. An interrupted edit or potentially mutating connected call pauses for review because the destination may already have changed. Verify the destination before approving another run.

**Internet access** starts off for new bots. Turning it off removes web search and connected tools from the draft. Review and save to apply the change. Global Offline mode takes priority. Existing approvals retain their original scope.

Enable **Let Qwen choose the steps** to let the bot select tools, inspect results and decide what to try next. **Bash** runs generated commands in a disposable offline Linux VM. It can read the entire selected project, including hidden files. **Edit named text files** grants separate permission to modify up to eight existing files, one project-relative path per line. The bot checks the original content before saving and reads each change back. Interrupted edits pause for review. Use a dedicated project folder and review its changes before running modified code.

Approval covers the selected skills, project permissions, fixed web query and connected calls. A connected tool may change external data on every run. Review its inputs carefully. Chat questions do not trigger connected calls. Changing a tool definition, removing a server or clearing its approvals requires review. A network routine waits while offline. After an interruption, an approved repeatable read can recover once. A routine with a potentially mutating tool pauses for review instead of replaying it.

### Local memory and live checks

**Settings → Profile** asks only for an optional name. **Settings → Memory** is on by default. Main chat can save short statements about you, your preferences and project decisions with local search vectors. Review or forget individual memories there. Turning memory off pauses learning and recall. Your name and the current conversation remain available. Removing a saved memory leaves the original chat intact. Keep secrets out of chat.

**Use related chats in the same project** defaults to on and respects an existing opt-out. When enabled, main chat can search up to 12 recent eligible exchanges from each of eight other active chats in the same project. When an answer includes context from another project chat, open **Related chats** beneath the answer to revisit the source. Session details show the connection in both directions. Archived chats are hidden. Side chats keep their existing sharing controls. Local embeddings rank relevant notes, earlier turns and related decisions. The cache holds up to 512 half-precision vectors and searches only material in the current request.

For follow-ups about current state, the agent can reopen a file, check Git status, diff or history, read recent output from the current terminal, or inspect the visible built-in browser page. These checks never rerun terminal commands, click controls or reload the page. Browser inspection requires web access. Preview only disables both pane snapshots. A snapshot can include up to 3,200 characters in chat history. Clear sensitive terminal output before asking for a check.

### Security by default with Apple Virtualization

Tackhammer runs Bash in a local Linux VM using [Apple’s Virtualization framework](https://developer.apple.com/documentation/virtualization). Terminal, Files, Changes and agent search share the selected workspace. Without a project, the first live command creates a private folder for that chat. Terminal keeps its shell across commands and tab switches. It uses the Linux equivalent of your Mac login shell for Zsh, Bash or sh, with Bash as fallback. The prompt displays the folder, Git branch and change indicators. Host dotfiles, plugins and credentials are never imported automatically. The separate `/bash` command uses Bash in the same live folder. Project builds use filtered copies. The Mac app still reads selected workspace files directly and runs with your macOS permissions.

- **Offline Mode** in the approval menu removes the VM network adapter and turns off web tools, downloads and MCP. The live workspace VM always runs offline. Temporary VMs and build VMs can use the network when allowed.
- **Auto** allows terminal commands to read, modify and delete files in the selected workspace, including hidden files. **Ask first** confirms a terminal session before its first command and reviews each `/bash` command separately. **Preview only** disables both. Switching projects, sessions or approval modes ends the terminal.
- The live mount is at `/shared`. Agent search indexes supported text files, subject to file limits and exclusions. Use Files for other formats.
- **+ → Share a folder…** turns on Offline Mode and exposes one local folder to Terminal and `/bash` at `/shared` using [VirtioFS](https://developer.apple.com/documentation/virtualization/vzvirtiofilesystemdeviceconfiguration). Reads are live, with no project copy. The guest cannot write back. Choose a narrow folder because hidden files are visible and command output can remain in chat history.
- **Local VM → Stop sharing and end session** revokes the share. Closing the terminal, switching sessions or turning off Offline Mode also ends sharing. Offline Mode stays on until you switch it off.
- For temporary edits choose **Temporary sandbox** or **Temporary project copy** in the terminal menu before starting. Those files disappear when the terminal ends and stay separate from agent search.

## Download for Apple Silicon

**[Tackhammer 0.1.1](https://github.com/dmikey/tackhammer/releases/tag/v0.1.1)** · Developer ID signed · 2.7 GB

Python, Qwen, and the Linux VM come bundled. No account, Xcode, or Homebrew required. Open **Scheduled** (⇧⌘J) to set up your first recurring task.

**1. Download all three files** into a new folder. GitHub’s file size limit means the app comes in two parts.

[Part 1 · 1.99 GB](https://github.com/dmikey/tackhammer/releases/download/v0.1.1/Tackhammer-0.1.1-arm64.zip.part-aa) · [Part 2 · 713 MB](https://github.com/dmikey/tackhammer/releases/download/v0.1.1/Tackhammer-0.1.1-arm64.zip.part-ab) · [SHA256SUMS](https://github.com/dmikey/tackhammer/releases/download/v0.1.1/SHA256SUMS)

**2. Verify and join the parts.** In Finder, right-click the folder and choose **New Terminal at Folder**. Run this command.

```sh
shasum -a 256 -c SHA256SUMS && cat Tackhammer-0.1.1-arm64.zip.part-aa Tackhammer-0.1.1-arm64.zip.part-ab > Tackhammer.zip
```

**3. Install.** Once both parts report `OK`, double-click `Tackhammer.zip` and drag **Tackhammer.app** into **Applications**. If verification fails, download the affected part again.

> Signed by **Developer ID Application: Derek Anderson (2GTL2L66E7)**. Apple has not notarized this build. macOS may warn you or block the first launch.

**Using a MacBook Neo?** Start with **Low** for quick questions and small edits. It favors the smaller local model, leaving more of your [8 GB of unified memory](https://www.apple.com/macbook-neo/specs/) for your editor and other apps. We’ve benchmarked Tackhammer on an M1. We haven’t verified it on the Neo yet.

<a name="get-started"></a>


## Build from source

You'll need an Apple Silicon Mac, Xcode Command Line Tools, a current macOS SDK, and Homebrew Python 3.12 under `/opt/homebrew`. Keep the checkout on a local disk. Allow about 2.7 GB for the models, plus room for Python, the VM, and the app bundle.

**Download once.** Run these commands while online to fetch the public weights, dependencies, and pinned Alpine Linux files.

```sh
git clone https://github.com/dmikey/tackhammer.git
cd tackhammer
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r workbench/requirements.txt
.venv/bin/python setup_models.py
.venv/bin/python workbench/setup_guest.py
zsh workbench/setup_mermaid.sh
zsh workbench/setup_whisper.sh
.venv/bin/python -m pip install --only-binary=:all: --target .mcp-sdk mcp==2.3.0
./workbench/build.sh
open "$HOME/Applications/Tackhammer.app"
```

**Work offline.** Local builds install and update `~/Applications/Tackhammer.app` after verification. Quit and reopen the app to load an update. The bundle carries Python, MLX, models, adapters, the MCP SDK, and VM assets. This is a local build, unsigned for distribution.

Shell and build VMs have internet and local network access by default. Project code can transmit files. **Offline Mode** removes the network device and disables downloads, web tools and MCP. Patch checks and benchmark guests always run offline. The Mac app runs with your usual file permissions. Browsing, web searches, remote MCP connections, and new downloads need a connection and can send data off your Mac. [Read about external tools and sign-in](workbench/MCP.md).

## Benchmarks

**The local mini-SWE-agent loop passed 12 of 12 known SymPy issues on the M1 with Qwen3 0.6B.** These development cases informed the repair heuristics. None of these runs is an official SWE-bench score. The older 12/12 used a separate hand-written operator solver.

**Cross-repository check on the M1.** We froze [one new Lite issue per repository](workbench/swe/evidence/unseen-12.json) across 12 repositories before prediction. The Qwen3 0.6B mini-SWE-agent produced [four candidate patches and eight empty submissions](workbench/swe/evidence/unseen-12-predictions.jsonl). **Zero repairs were verified.** Only the SymPy baseline reproduced its expected failures and passing tests, and the agent submitted no patch there. The other 11 baselines were unavailable in the bundled VM, including missing dependencies, compiled packages and a guest disk limit. All four candidates still need independent grading. The [run report](workbench/swe/evidence/unseen-12-m1.json) records 19.49 seconds for prediction, 70.92 seconds for baseline and patch checks, 444 MB peak MLX allocation and 732 MB peak predictor RSS. The model's pretraining exposure is unknown.

**Environment regrade.** [The independent regrade](workbench/swe/evidence/cross-regrade-m1.json) reproduced six of twelve clean baselines, up from one. Both models verified zero repairs. The 0.6B retry produced four submissions identical to the original file, and the 4B trial produced five. The release excludes the extra retry. Reproducing failures measures evaluator coverage. These cases are now a known evaluation set.

To repeat the local check with the Lite metadata and base guest dependencies cached, run `python3 guest_profiles.py`, `python3 unseen.py fetch` and then `python3 replay_bundled.py --small --unseen` from `workbench/swe`. Replays reuse the same case list. The original predictions predate the lookup optimization.

**Impulse lookup.** The decoder stores a single position for unique tokens and trims older matches in batches while preserving the last 32. A separate CPU microbenchmark using three synthetic histories (constant, varied and repeating) measured 11–19% lower median lookup and planning time and 11–79% lower peak Python index allocations. The regression test checks all 20,480 positions. The updated development replay matched the compact run’s prediction hash and passed 12/12 in 36.45 seconds with 722 MB peak predictor RSS. Full replay time remains above the earlier 34.44-second result.

| Development run | Strict passes | Total time | Peak MLX | Peak predictor RSS |
| --- | ---: | ---: | ---: | ---: |
| [Initial agent](workbench/swe/evidence/mini-agent-m1.json) | 1/12 | 130.91 s | 2.50 GB | 2.67 GB |
| [Previous 4B](workbench/swe/evidence/mini-agent-impulse-m1.json) | 4/12 | 77.67 s | 2.42 GB | 2.67 GB |
| [Experimental 4B](workbench/swe/evidence/mini-agent-small-m1.json) | 4/12 | 90.84 s | 2.44 GB | 1.13 GB |
| [Small model and revised repair tools](workbench/swe/evidence/mini-agent-small-m1.json) | 6/12 | 59.01 s | 0.45 GB | 0.72 GB |
| [Parallel verification experiment](workbench/swe/evidence/mini-agent-coverage-m1.json) | 6/12 | 46.24 s | 0.43 GB | 0.74 GB |
| [Small model with parallel verification](workbench/swe/evidence/mini-agent-coverage-m1.json) | 7/12 | 38.80 s | 0.45 GB | 0.72 GB |
| [Offline recursion diagnostics and parallel verification](workbench/swe/evidence/mini-agent-cycle-m1.json) | 8/12 | 37.52 s | 0.45 GB | 0.74 GB |
| [Traceback lookup and disk-backed verification](workbench/swe/evidence/mini-agent-components-m1.json) | 8/12 | 43.33 s | 0.45 GB | 0.74 GB |
| [Multi-edit agent, two guests](workbench/swe/evidence/mini-agent-compact-m1.json) | 12/12 | 46.49 s | 0.38 GB | 0.74 GB |
| [Same agent, compact verification](workbench/swe/evidence/mini-agent-compact-m1.json) | 12/12 | 34.44 s | 0.38 GB | 0.74 GB |

Both 12/12 runs produced byte-identical prediction files and matching test receipts across 380 collected tests in the targeted upstream files. The compact run took 13.55 seconds for prediction and 20.89 seconds for verification. It used up to three offline 256 MiB guests, compared with two 384 MiB guests. Guest limits are separate from predictor memory. These are individual runs on the M1. The initial compact experiments failed during guest setup and one prediction run had an import error. Those runs are excluded.

The four new repairs use project code and issue examples to handle empty recursive collections and inconsistent key normalization, misplaced layout annotations, child formatting and expression grouping. Related changes can be checked together in one file. The tools were developed on these known failures after inspecting the earlier solver. They derive edits from source patterns without task IDs or stored patches. Generalization to unseen projects remains unmeasured.

Ten predictions used source-based tools, including two edits supplied in issues. Two used constrained 0.6B decisions totaling four generated tokens. This result measures the hybrid agent. It does not establish a decoder throughput increase. Compared with the previous 8/12 release, peak MLX allocation fell from 445 MB to 377 MB and predictor RSS stayed near 0.74 GB.

For a Python recursion error with a single fenced reproducer, the agent can run the example in an offline VM, infer a guard from repeated calls and check the proposal in a fresh VM. Finishing the example alone cannot establish correctness. Review the diff and the test results.

Automatic chat keeps a warm 4B model and can use 0.6B for constrained decisions on a cold start. It uses 4B for open-ended model edits in this loop. Focused Python edits can read files up to 128,000 bytes and send a numbered excerpt to the model. Applying a patch still requires the reviewed diff and a matching source hash.

The predictor receives issue text and a checkout. It uses benchmark-specific repository retrieval and Impulse ranking with the [mini-SWE-agent repair loop](workbench/swe_agent.py) shared by chat edits. Predictions are frozen before targeted upstream tests run in offline VMs. Evaluation tests are withheld during repair. Chat can run available project tests on a proposed edit inside an offline VM.

With the 12-case cache and installed runtime available, run `python3 workbench/swe/replay_bundled.py --agent --small --compact` with the updated VM helper. Replace `--compact` with `--parallel` for two 384 MiB guests or omit it to run one guest at a time. Remove `--small` for the 4B loop. Omit all flags for the separate operator baseline.

**M1 prompt reuse.** On four related Qwen3 4B prompts of about 1,000 tokens, all greedy outputs matched with and without reuse. The three repeat prompts reused 768 tokens each. Median prefill fell from 4.50 to 1.17 seconds. The retained prefix used 60.2 MB under a 64 MiB cap. This small paired test measures prefill only. Reproduce with `PYTHONPATH=. .venv/bin/python experiments/metal_next_bench_prefix.py --sizes 42 --cache-mib 64`.

| Selected SWE-bench Lite issues | Strict passes | What the run measured |
| --- | ---: | --- |
| [First pass on a separate set of 11](workbench/swe/OPERATORS.md) | **1/11** | The small specialist [fixed a generator](workbench/swe/evidence/verified.json) that reused a mutable dictionary. Both failing tests and 40 regression checks passed. |
| [First attempt on the next 12](workbench/swe/LAYERS.md) | **0/12** | The layered solver proposed one patch. Its failing test stayed red. |
| [Development replays of those same 12](workbench/swe/LAYERS.md#structural-repair-replay) | **3 → 7 → 9 → 12** | We used failure traces to improve the experimental solver. The final two runs produced identical patches. |

A strict pass requires a reproduced failure on the unmodified checkout, all named tests passing after the patch, and a successful pytest exit for the targeted upstream files in the offline Apple VM.

| M1 development replay | Passed | Prediction + verification | Peak prediction RSS | Peak MLX allocation |
| --- | ---: | ---: | ---: | ---: |
| [Run 1](workbench/swe/evidence/boundary12.json) | 12/12 | 91.77 s | 728 MB | 415 MB |
| [Run 2](workbench/swe/evidence/boundary12-repeat.json) | 12/12 | 128.36 s | 712 MB | 405 MB |

The runs overlapped during cache recovery, so use them to check reproducibility. Timings exclude baseline preparation. Memory figures overlap and exclude the VM. See the [M1 performance study](workbench/M1-STUDY.md) for separate inference measurements.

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

The default uses the 0.6B repair specialist. Pass `--fallback` to also use the local 4B model or `--check` to inspect the cache. The runner starts the solver and verification subprocesses under a macOS network-deny profile and tests it before inference. Each run writes its own folder under `workbench/swe/runs/`. Shell and build VMs have internet and local network access by default. Project code can transmit files. **Offline Mode** removes the network device and disables downloads, web tools and MCP. Patch checks and benchmark guests always run offline. The desktop app resolves weights offline but explicit web tools still require connectivity.

[Full procedure and scoring limits](workbench/swe/OPERATORS.md)

</details>

## Development

Start with the [contributor guide](CONTRIBUTING.md) for the source layout and offline tests. See [decoder experiments](experiments/README.md) for the M1 benchmarks, routing methodology and reproduction commands.

## Build a release

[GitHub Actions](https://github.com/dmikey/tackhammer/actions/workflows/mac.yml) compiles the app and VM helper and tests navigation and chat formatting on Apple Silicon. To build a signed copy, a maintainer can choose **Run workflow** on `main`, enter a version such as `0.1.1`, and optionally select **Create a draft GitHub release**.

Review the commit and approve the `release` environment to sign. The workflow checks the Developer ID signature and VM entitlement and produces a signed artifact. Drafts stay unpublished until a maintainer tests and publishes them. These builds do not include Apple notarization.

## Open source

Tackhammer's original code is licensed under [Apache 2.0](LICENSE). [Model credits](WEIGHTS.md) cover third-party weights. The app's **About** window includes bundled notices. Model binaries, local chats, downloaded project snapshots, and upstream test fixtures stay out of the repository.

<div align="center">

**Download once. Work offline. Build big things.**

</div>
