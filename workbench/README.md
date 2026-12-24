# Tackhammer

Open the built app in the parent directory. Start a session and send a question from the composer without choosing a project or file. Automatic routes between local Qwen3 models. The model selector also offers local 4B. Chat replies carry context from earlier messages in the session.

To propose a software edit, choose a workspace and attach one source file using + → Files and folders. Describe the edit and send it from the same composer. Review the patch from its conversation card or toggle Changes in the toolbar. Export saves a standard Git patch. Preview leaves the source file untouched.

Hover over the waveform in the toolbar for the current inference stage, model, token count, decode rate and MLX allocations. Click it to keep the popover open. These readings track inference activity and MLX memory. Sessions are saved locally in Application Support.

## Settings

Open the gear at the bottom of the sidebar. **General** shows runtime components and chooses a worktree location. **Skills** imports and enables or disables instruction files. **Specialists** controls which research roles are available and shows bundled adapter sizes. **Plugins** saves [MCP connections](MCP.md).

**Installed components** shows the available checkpoints. Medium routes ordinary chat and unsent drafts to 2B when it fits. Checkpoint-specific adapters stay on compatible weights. Some changes to prior facts need at least 2B. Heavy requests 4B for normal chat and pauses if it cannot fit. The inference monitor shows the active model. Deterministic tools can run without a model.

Source setup includes 2B by default. Set `TACKHAMMER_Q35_DIR` to a folder with the pinned 0.8B, 2B and 4B directories to reuse local files. Full portable builds can explicitly omit 2B with `TACKHAMMER_BUNDLE_2B=0`. Release packaging requires all three. It creates the chunk manifest and removes downloadable packs from a disposable staging copy before signing. Keep the original portable build for fully offline installs.

## Project actions

Select an empty folder and ask “Create a Node.js app that says hello world”. Python, Rust, Go and Elixir also support simple console output. With cached tools, Tackhammer tests the generated project and verifies its output inside the offline VM before writing new files. Existing paths are protected. In Offline mode with no cached toolchain, generated console files can be saved as unverified. Ask “Run it” to launch the saved app again in a disposable VM. This is a bounded command, not a persistent server.

Tackhammer recognizes go.mod and mix.exs alongside Cargo.toml, package.json and Python manifests. Use “Build this project”, “Run tests” or “Is this project ready?” to select checks. Node builds check syntax. Go uses the Go toolchain and Elixir uses Mix. For these five stacks, a diagnostic pointing to a small source file can trigger a single-file repair proposal. Review it in Changes.

Use the magnifying glass beside New session (⇧⌘F) to search titles, project names, prompts and answers including archived and side chats. Enter opens the first match. Escape clears the search.

Choose a folder under Projects. Ask “Create a Rust project”, “Build this project” or “Run tests”. Follow the plan and exit code in Activity. Use `/tools` for cache status. Rust supports `/build`, `/check` and `/test`. Python builds check syntax. JavaScript supports syntax checks and Node tests. Ruby supports test scripts. First use downloads an Alpine toolchain to Application Support. The VM installs cached packages into its disposable filesystem and checks a copy of up to 5,000 files or 32 MB. For offline work, vendor any required project dependencies. Compiled binaries stay in the VM. Ask to build and test a Rust project to run both commands in one disposable guest. A small Rust file can receive successive mini-SWE edits while diagnostics improve. Each retry checks the cumulative candidate in a fresh guest and keeps the original on disk for review. A second file or stalled diagnostics stop the repair with an explanation.

“Create a webpage that serves index.html” creates a starter if absent. The static preview serves only a snapshot of index.html on loopback for ten minutes, with scripts disabled. Use `/serve` to refresh and `/stop-preview` to stop. The Changes pane labels session activity including New, Changed and Opened. Use `/status` for current Git status.

Use + → Install a skill or agent to import a SKILL.md with name and description front matter or a TOML file with name, description and developer_instructions. Only instructions are imported. List them with `/skills` or `/agents`, and mention `$skill` or `@agent`. Project-specific definitions belong in `.tackhammer/skills/<name>/SKILL.md` and `.tackhammer/agents/<name>.toml`. Attached edits include bounded AGENTS.md guidance from the project to the source folder. Use `/instructions` to inspect root guidance.

## Editing and approvals

Automatic selects the Impulse-trained route on short record edits in the measured task family and uses Qwen3 4B for general requests. Literal replacement is deterministic and requires a unique match. General edits in chat and selected-file previews use mini-SWE-agent with local Qwen3 4B. Each turn can request a source window or propose a replacement for visible lines. Syntax errors and failed checks return to the agent. Repeated actions, six model steps or a 180-second budget checked between steps end the focused loop. Small files can receive a complete-file retry after a format stall. Review existing file changes in Changes. Chat can test a snapshot with cached tools in the offline VM when permissions allow. Preview skips project tests. New files, rewrites and specialist requests retain the complete-file bridge. Starters, Git commands and builds use dedicated tools. The workspace is never passed to an unrestricted shell runner. The UI worker holds one model at a time and releases the model after 90 idle seconds and can stay alive for a local preview. With the app closed, its input pipe closes and the worker exits.

Ask first prompts before plans, shell commands and web searches. Enable Offline Mode in the permissions menu to remove the VM network adapter and disable downloads, browsing, web search and MCP. Online shell and build guests can access the internet and local network. Project code can transmit files. Preview only disables guest checks and worktree creation. Worktree creation still requires choosing a destination. Approve for me (Auto) allows VM commands, toolchain downloads, new starter files, local previews and direct Bing queries. Existing-file patches require review in every mode. The macOS process runs with user privileges. Workspace containment here is enforced by the editor backend.

The separate Apple Virtualization patch-check guest has one virtual CPU, 384 MiB RAM, no network interface, no disks and no shared folders. It receives the patched candidate in a temporary initramfs. The guest verifies the content digest and checks shell syntax for .sh files. Python syntax is checked on the host with AST parsing. Project tests run separately through the project agent. The guest kernel and root filesystem are validated against pinned SHA-256 digests. Their current provisioning files are in guest/.

Use Create detached worktree to choose a destination outside the active repository, including an external volume. The preflight estimates tracked bytes from HEAD and checks destination free space. It requires the larger of 256 MiB or twice tracked bytes plus 64 MiB. Git shares the object database, skips hooks and disables configured checkout filters. The worktree contains tracked HEAD files and excludes uncommitted changes. Its metadata remains in the original repository. To clean up a checkout when finished, use Git’s worktree removal command in the original repository.

## Rebuild and verify

Install workbench/requirements.txt into the existing .venv, then run workbench/build.sh. Swift and the Apple Virtualization framework are provided by the macOS development tools. The build ad hoc signs the guest helper with the virtualization entitlement. Models and the guest kernel are external to the app bundle. For the guest, the pinned Alpine ARM64 rootfs is alpine-minirootfs-3.25.0-aarch64.tar.gz. Use the v3.25 ARM64 netboot vmlinuz-virt, extracting its gzip-compressed ARM64 Image payload. guest_check.py has the expected digests.

Run workbench/smoke.py and workbench/worktree_smoke.py for file and disk guards. Run workbench/software_bench.py for three small software edits through the same mini-SWE-agent backend. The general cases here target one selected file. There is no official SWE-bench score from this run.

## Workspace tools and context

Select a Git workspace to ground conversations in its tracked and unignored source files. The studio keeps an incremental in-memory SQLite FTS index. It retrieves a small set of excerpts and shows the exact paths and line ranges supplied to the model. Choose a reference to attach that file for an edit. Indexing skips binary files, symlinks, hidden paths and common dependency/build directories. It caps the number and size of files and excerpts to limit memory and prompt length.

Use the + menu or type /status, /diff, /log, /search followed by a query, or /read followed by a project-relative path. A few common Git phrases also use these deterministic tools. The model does not execute shell commands. Choose Apply reviewed patch in the Changes panel to write the exact preview to the working tree. The studio asks for approval, checks the source hash so a stale patch cannot overwrite newer edits, and leaves changes unstaged. The worktree picker and optional offline VM check remain available.

The M1 chat router uses a small local policy trained via Impulse on paired measurements from the two Qwen models. Workspace tools run directly. Attached-file edits retain the specialist router and the exact-edit LoRA. The memory-first Metal decoder keeps one model loaded and uses an 8-bit KV cache for both routes. Incremental response text and the resource monitor update during decoding. The coding-router benchmark uses generated prompts and strict exact-answer scoring. It does not measure general repository repair.

## Session organization and local sharing

Side chat has its own Low, Medium or High effort setting, initially Medium. Use the ellipsis to pause main-chat context, copy the thread or clear the side conversation. Existing side messages retain any earlier context. The plus menu copies a reply to the other draft without sending it. Replies share a 4,096-token window with the prompt. Continue reply starts a new generation from the previous answer’s tail.

Use a session's ellipsis or context menu to rename, pin, archive, restore, or delete it. New sessions do not remove archived sessions or trim saved turns. Deletion asks for confirmation. Type an existing session's unique title in an ordinary message, or use @ followed by the quoted title. Archived and ambiguous titles are skipped. Click the filled pin to return a session to its project or Recents. Tackhammer links that session and supplies a bounded excerpt for that request. Both sessions must belong to the same workspace. This is local coordination on this Mac. It does not synchronize to other computers.

Tackhammer automatically selects up to three read-only specialists for project questions with matching sources. Implementation, Tests, and Review read separate ranked source excerpts and send short findings to the main answer. Agents run sequentially on Qwen3 0.6B with the chat LoRA, even on High. The main answer uses the selected routing policy after research finishes. This avoids multiple concurrent weight sets. Open the details popup to see their progress and findings. Simple chat skips research. During a reply, press the square Stop button or ⌘. to interrupt. Enter queues a follow-up. Stop pauses queued messages until you resume them.

## Network, Bash and MCP

Direct time and date questions read the system clock locally. The local model receives fresh clock and weather readings. If a rewrite changes the reading, Tackhammer displays the original. Current weather questions with a named city use Open-Meteo. In Ask first, review the location before the geocoding request. Auto can send the city directly. The weather request uses the matched coordinates. Results include local time, conditions and attribution. Offline blocks both requests. Direct questions about current releases, prices or news can offer a Bing query for review.

Use /web or + → Search the web. Outside Auto, Tackhammer requests approval for the exact query. It sends only that query to Bing's public search endpoint. Results are clickable. Use /bash for an explicit Bash command. Tackhammer runs Bash after approval or in Auto in an isolated Apple VM with no host mount by default. Choose **+ → Share a folder…** to expose a live, read-only directory at `/shared` to Terminal and `/bash`. This enables Offline Mode. Close the terminal tab to revoke access. Bash output and runtime are capped. It is useful for isolated commands. The selected repository and its build dependencies are not provisioned into that guest.

The read-only MCP server uses stdio and exposes workspace_search, workspace_read, workspace_files, git_status, git_diff, and git_log. Configure the client to run the project .venv/bin/python with workbench/mcp_server.py and --workspace followed by the absolute repository path. See [MCP setup](MCP.md) for external servers.

Tackhammer can read workspace conventions from .impulse/instructions.md or a root AGENTS.md. Store imported Markdown command prompts under .impulse/commands/<name>.md. Optional YAML front matter is skipped and $ARGUMENTS is substituted as text. Shell interpolation and installation hooks are not run. Use /studio to see current settings, and /studio engine auto, small or large to change the default. Settings persist locally. The thumbs mark outcomes in local history without automatically uploading or training on chats.

## Python and notebooks

The preview checks Python syntax without running the program. Attach a notebook cell as example.ipynb#cell=2. Notebook cell numbers start at 1. The patch replaces just the indicated source field and retains cell IDs, metadata and previously captured outputs. Existing outputs may become stale. Cells containing IPython magics may require a manual edit. The MCP read tool and Tackhammer /read accept the same selector. The corpus embeds notebook source only and uses cell-relative line references.

## Routing and memory

The memory-first Metal path remains the default. A single 0.6B base supports in-place loading and removal of the exact-edit, conversation, or tool-selection LoRA. Choose 0.6B chat LoRA to try the experimental chat adapter. /assist uses the optional tool classifier, with a limited read-only execution allowlist and explicit approvals for Bash and internet access. The adapter tests use generated examples and are too small to establish general tool competence.

Automatic uses the Impulse chat tree. It keeps a warm 4B model for the first two otherwise-small requests to reduce swap overhead. The prefix cache can reuse exact 128-token boundaries within one session, checkpoint, adapter and precision configuration. Tackhammer caps it at 64 MiB and invalidates it on weight or adapter changes. The separate prototype measured eligible repeated prefixes. Retrieval and conversation changes may reduce the reuse rate.

The embedder uses local Potion Base 8M assets under workbench/embedding. Fetch config.json, tokenizer.json, and model.safetensors from minishlab/potion-base-8M if rebuilding on another machine. The semantic search combines cosine-ranked static embeddings with SQLite BM25 and reciprocal-rank fusion. It includes path context, limits excerpts and retains no on-disk vector index. Keyword-only search remains available if the optional assets are absent. The fixed scope and limits are intentional on a 16 GB M1.

You can also ask for supported tools in plain language. “Can you search the web?” asks for the topic, and only likely topic replies become queries. Tackhammer shows that exact query for approval. “Show me Git status,” “read settings.py,” and “search the workspace for invoice_total” use the installed read-only tools directly. Slash commands remain shortcuts. Conversational discovery covers Tackhammer's registered tools and does not automatically install external MCP servers.

## Tackhammer workspace

Use + or Command-U for files or project folders. A project can be a Git repository or a plain folder. Saved code blocks, exported patches and applied files appear under Changes → Files in the current session, with Quick Look and Finder actions. Markdown previews use project-relative local media on their own line. Media is previewed on the Mac. Qwen does not analyze pixels or audio. Generated code stays a proposal until saved or applied.

Use + → Browser, or type “Open https://example.org”. For the current page, try “click Documentation”, “scroll down”, “summarize this page” or /browser with a goal. The private MCP connection between the local worker and the right-hand WebKit view supports snapshots, open, hover, click, type and scroll. Browser actions require individual approval. Preview only disables browsing. The agent sees bounded page text and control labels, and can only type text supplied in the goal. It cannot control the desktop cursor, access browser profiles, inspect arbitrary frames or run custom JavaScript. Some sites reject synthetic input. Up to three actions are possible per request. Closing or switching sessions releases the nonpersistent view. Browser history within a session and local chat transcripts are separate. Text from a browser response can persist as part of a saved chat.

See [M1 study](M1-STUDY.md) for local comparisons and limitations.

## Python repair previews

With automatic routing (Medium), attach a small Python file and name the function in your request. For example, “stream() reuses mutable state”. When the request and model agree on a supported copy or ordering change, the repair adapter proposes a scoped patch. Ambiguous or unsupported edits go through the existing workflow. The narrow route is skipped when the 4B model is already warm to avoid unnecessary swaps. Check the diff before applying it. The separate [SWE-bench experiment](swe/OPERATORS.md) tests a broader set of repairs.

### Web specialist

Attach a source file, then ask for a focused edit such as “Set the button variant to outline”, “Use an updater function for this toggle”, or “Keep this query fresh for 30 seconds”. Review the patch before applying it. Low and Medium can use the [web LoRA](lora-web/README.md). Medium keeps a resident 4B model warm when already loaded. High uses 4B. See Settings → Specialists → Bundled LoRA adapters for the installed size.

High and a warm 4B on Medium can use the 4B web adapter. For ambiguous `/assist` requests the corresponding tool adapter chooses a label. Predictions can directly invoke only read-only workspace lookups. General 4B chat uses the unmodified checkpoint.

Run `python workbench/specialist_smoke.py` from the repository root with the local models installed to trace the three research calls and the final 4B answer. Run `python workbench/large_bench.py` to compare unadapted and adapted outputs. On the M1, tool labels matched 16/18 and 18/18 respectively. Focused line edits matched 12/12 for both. These small synthetic checks exclude fallback edits and do not measure SWE-bench performance.

### Managing the workspace

- Right-click a project and choose **Remove Project…** to detach its sessions. Files stay on disk. Chats move to Recents and keep their pinned or archived status.
- Choose **… → Delete Page…** in the Pages list or the page editor to delete a saved page. Closing a tab keeps the page.
- Use **+ → Side chat** to start another thread. Each has its own history, draft and context setting. One generation runs at a time.
- Without a project, a new console, React, Rust or HTML starter gets a Git folder under `~/Library/Application Support/Tackhammer/Sandboxes` after approval. The local Linux VM runs checks on a copy. The terminal has a separate session.
- The monitor estimates avoided API charges using tracked local input and output tokens. The fixed comparison averages [Gemini 3.1 Pro Preview](https://ai.google.dev/gemini-api/docs/pricing) and [Claude Sonnet 4.6](https://platform.claude.com/docs/en/about-claude/pricing) at $2.50 per million input tokens and $13.50 per million output tokens. It excludes electricity, caching and provider-specific tokenization.

### Plans and results

Try “Check Git status, run tests, then show the diff” or “Make sure this works”. The first request names the steps. The second inspects supported manifests and selects build or syntax checks and tests. The Activity list records the plan and the returned results. A failed check stops dependent actions. A proposed repair still needs review. The planner supports specific actions and cannot execute arbitrary prose.

Live lookups use registered providers. A skill extracts the required input and requests missing information. The worker checks permissions before a provider runs. A generated search promise is never evidence of a completed lookup. To add another built-in lookup, register its matcher, provider, plan and result handler in `live_skills.py`. Project instructions cannot install an executable handler.

With an empty composer, press ↑ to recall sent messages and ↓ to move forward. Each side chat has its own history. Editing a recalled message returns the arrows to normal cursor movement.

The inference monitor counts input and generated tokens across completed local model calls, including research roles. Lifetime starts when this version is installed. Daily, weekly and monthly totals follow the Mac’s calendar. Older sessions and interrupted workers cannot be reconstructed.

## Generated files and offline previews

Open **Files** beside chat. Attach a CSV, TSV or XLSX table and ask “Build a dashboard from this table.” With the dashboard visible, try “Make it dark, add a monthly breakdown and export a PDF.” Choose a destination in the save dialog. A monthly view needs a date column such as YYYY-MM-DD. The dashboard includes the table in the HTML file, so share the export only with people who can see the entire dataset.

Generated work opens directly in Files. Switch between Preview, Source and Show changes. Use **Open → Attach to chat** for an edit or open the file in your editor. The default offline terminal shares the live folder at `/shared`. A session without a project uses its own local folder. The version menu previews earlier drafts. **Restore** saves a new version and keeps later drafts available. The copy button copies source. Export saves source or a PDF of the preview. The dashboard’s interactive controls are temporary. Request changes in chat to save the new defaults.

Use `/artifact` with a description to start a separate piece of work. The panel supports standalone HTML, SVG, CSV, text, Markdown, slides separated by a line of three hyphens, Mermaid and code. Pictures can be saved as SVG with an embedded image and recordings as timestamped text. Code projects stay in their original folders. Older chat links offer to save the previous work to Files.

Versions are stored locally with the chat. Each version can contain up to 2 MB of source. Use manual edits for model rewrites beyond 4,500 characters. Table dashboards support up to 10,000 data rows and 128 columns, subject to the source limit. The chart shows up to 60 groups and the sample table shows 25 rows. Preview HTML uses inline assets and scripts. Exported HTML can run JavaScript outside of Tackhammer when opened in another browser.

For developers building from source, run `zsh workbench/setup_mermaid.sh` once from the parent directory to fetch and verify the pinned Mermaid package before building. The app includes the renderer and its license. No diagram service or runtime download is required.

### Review a design

Open a generated file in **Files → Preview**. Choose **Review → Review visible area** to freeze the screen. Click a detail, describe a change, and choose **Pin note**. If a matching label is detected in the source, **Quote** inserts it into your note. The first pin saves a private image with the chat on this Mac. **Export → Save visible area as PNG** saves a clean image separately.

Reopen a review from the Review menu. Select a pin to jump to its note. Use the circle to resolve or reopen it, or right-click to delete it. **Copy brief** includes only open notes. On the current file, **Draft revision** prepares an editable message. Keep the file selected while you send. The model receives the written feedback and relative positions. It does not receive the screenshot. Review changes before resolving notes. A changed file or earlier version can still supply a brief.

For HTML, select a detail in the current review and choose **Edit text**. Confirm the existing label, type its replacement and choose **Save version**. This local edit requires one complete, unique plain text label. It checks the preview and preserves the source outside that label. For layout changes or multiple instructions, use pins and **Draft revision**.

### Project work

Choose **Project work** in the sidebar. Add a task, optionally name a milestone and link a generated file from the current chat. Use the status menu to start, edit or delete a task. Click its circle to complete it, then use **Show done** to reopen it. The line beneath a task opens its original chat or file.

The view combines tasks and unresolved review pins across unarchived chats in the same project folder. Outside a project it shows only the current chat. Tasks live in local chat history and do not run automatically.
