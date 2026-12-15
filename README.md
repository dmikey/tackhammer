<div align="center">

<img src="workbench/assets/StudioIcon.png" width="112" height="112" alt="">

# Tackhammer

**Local AI that does big things.**

A free, open-source coding studio for Apple Silicon.<br>
No account. No subscription. No internet needed after setup.

**[Download for Apple Silicon](#download-for-apple-silicon)**

[Build from source](#build-from-source) · [User guide](workbench/README.md) · [Model weights](https://huggingface.co/dmikey/tackhammer) · [Benchmarks](#benchmarks)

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

Use **⇧⌘F** in the sidebar to search sessions. Ask “Can you build this project?” with a project folder selected. The first build for each language needs a connection to cache its toolchain. Later builds run offline with locally available dependencies. [Project actions and permissions](workbench/README.md#project-actions) explains what Auto can run.

Leave the effort control on **Medium** for automatic routing. Pick **Low** for quick replies or **High** for harder questions.

## Download for Apple Silicon

**[Check GitHub Releases for signed builds →](https://github.com/dmikey/tackhammer/releases)**

Look for a release marked **Developer ID signed**. If the list is empty, the first public build is still pending. You can [build from source](#build-from-source) in the meantime.

The app includes Python, the local models, and the Linux VM. You don’t need a GitHub account, Xcode, or Homebrew to use a published build.

1. Under **Assets**, download the **arm64** ZIP and `SHA256SUMS` into a new folder. If the ZIP is split, download **every** `.zip.part-*` file instead of a single ZIP. Skip GitHub’s **Source code** archives.
2. Verify the download and join any parts using the instructions below, then double-click the ZIP in Finder.
3. Drag **Tackhammer.app** into **Applications** and open it. Choose a project with **+** to get started.

> **About the signature** — The signing identity is **Developer ID Application: Derek Anderson (2GTL2L66E7)**. These builds are signed without Apple notarization, so macOS may display a warning on first launch.

<details>
<summary><strong>Verify the download</strong></summary>

Open Terminal in the folder containing only the downloaded assets. This checks the files against the release checksums and joins split archives into `Tackhammer.zip` only if verification succeeds.

```sh
if shasum -a 256 -c SHA256SUMS; then
  if grep -q '\.zip\.part-' SHA256SUMS; then
    cat Tackhammer-*.zip.part-* > Tackhammer.zip
  fi
fi
```

If any check fails, download the affected file again before opening the app.

</details>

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
| [Development replay after inspecting those 12 issues](workbench/swe/LAYERS.md#structural-repair-replay) | **3/12 → 9/12 → 12/12** | We designed targeted transformations after inspecting the failures. Prediction and verification took 91.77 seconds on this development set. |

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

## Development

Start with the [contributor guide](CONTRIBUTING.md) for the source layout and offline tests. See [decoder experiments](experiments/README.md) for the M1 benchmarks, routing methodology and reproduction commands.

## Build a release

[GitHub Actions](https://github.com/dmikey/tackhammer/actions/workflows/mac.yml) compiles the app and VM helper and tests navigation and chat formatting on Apple Silicon. To build a signed copy, a maintainer can choose **Run workflow** on `main`, enter a version such as `0.1.0`, and optionally select **Create a draft GitHub release**.

Review the commit and approve the `release` environment to sign. The workflow checks the Developer ID signature and VM entitlement and produces a signed artifact. Drafts stay unpublished until a maintainer tests and publishes them. These builds do not include Apple notarization.

## Open source

Tackhammer's original code is licensed under [Apache 2.0](LICENSE). [Model credits](WEIGHTS.md) cover third-party weights. The app's **About** window includes bundled notices. Model binaries, local chats, downloaded project snapshots, and upstream test fixtures stay out of the repository.

<div align="center">

**Download once. Work offline. Build big things.**

</div>
