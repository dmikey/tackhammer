# A launch you can finish in Tackhammer

The first customer is a person shipping a small product on a Mac. They own the code, the writing, the launch graphics and the follow-up. The test is whether they can start with a rough idea on Monday, close the laptop, and finish the launch on Friday without rebuilding the context in another app.

## The first workflow

“Launch the new onboarding flow. Use our existing site, show me two directions, and get it ready for Friday. Keep everything private.”

| Moment | What the user should see | Proof that it worked |
| --- | --- | --- |
| Start | A one-page brief based on the project, with unknowns called out | Each borrowed fact or brand choice links to a file, user decision or source |
| Explore | Two different compositions of the same content | Both render at phone and desktop widths. Text, forms and links still work |
| Decide | Pin “use this heading” and “keep the original form” | The decision points to a version and survives a relaunch |
| Revise | Preview a small patch and compare with the original | Requested changes appear. Unrelated links, copy and form behavior stay intact |
| Prepare | A web page, newsletter draft and two social images based on the chosen design | Open actual files. Check dimensions, clipping, links and email compatibility |
| Finish | A short list of outstanding reviews and approvals | Each item opens its exact file or conversation. Nothing was posted |
| Return | A local reminder with a summary of what changed | One run, no duplicate, no claim of publication |

## Build in this order

### 1. Turn feedback into changes a person can trust

The first implementation captures a visible preview, stores pins against its version, offers matching local text, drafts open notes, and exports a clean PNG. Review status is manual. The draft contains text and coordinates. A point on a photo alone cannot identify a source element.

Next, connect a rendered element to its source. Start with text that appears exactly once. Keep file identity, version, original span and surrounding context. If there are multiple matches, highlight candidates and let the user choose. Make copy edits deterministic. Use Qwen for intent and wording. Generate a new version only after a diff and checks pass. Give the user a before/after slider, a small-screen preview and one-step restore.

Test repeated labels, nested markup, translated strings, dynamic text, scroll position, stale files and external edits. Never let a page supply a privileged tool instruction. A visual difference proves that something changed. A working control needs a behavior test.

### 2. Make one project remember the decisions

Build an inline **Work** view next to Scheduled. Begin with actual open notes, paused tasks, unsent approvals and failed checks. Group by project and then by deliverable. A row opens its evidence. Add owner, milestone and due date only where the user needs them. Let users promote a message to a task and merge duplicates. Keep an explicit distinction between “changed”, “checked” and “accepted”.

Use a small local index keyed by workspace, chat, artifact and version IDs. Treat original files and receipts as authoritative. Rebuild the index from those records. Retrieve only the relevant decision, selected version and outstanding constraints for each turn. Never use semantic similarity alone to choose a write target. Keep separate projects isolated, including branches with shared source history.

Start with local tasks. Offer optional Linear sync by stable remote ID with conflict presentation and an explicit write review. Closing a pin must never silently close an external issue.

### 3. Make the winning design reusable

Extract candidate colors, type styles, spacing and approved copy from project sources. Preview where each choice came from. Let the user approve and lock a small brand kit. Render a landing page, an email-safe version and two differently composed social sizes. Reflow text and reposition artwork for each size. Warn about missing assets and fonts. Keep editable source with exported files.

Avoid building a general vector editor first. Measure which direct operations users repeat. Prioritize text, alignment, spacing, color, crop and undo. Maintain Figma and Canva handoffs for work that needs richer editing.

### 4. Close the loop with routines

Schedule a private digest of changed files, failing checks and unresolved decisions. Each item links to the original evidence. A background chat task can work locally. Use separately permissioned Bots for external reads. Sending, publishing or changing remote records requires the applicable grant. Never replay an uncertain external write after a crash.

## How to tell whether this is better

Keep a fixed regression set and a separate rotating set of fresh projects. Run each on the same machine, first offline and then with Auto. Include one brand-new project, one existing repo with conflicting styles and one interrupted mid-revision. Compare against the current app with the same inputs. Record actual elapsed time, first usable preview, peak memory, manual corrections, switches to external apps, and whether the user accepted the result.

The release gate is no wrong-file changes, lost drafts, duplicate actions or unapproved publication. Count a launch only if a reviewer can open every required output and reproduce the checks. Report incomplete jobs and quality judgments separately. Investigate the first broken step before spending on training. Prefer small, deterministic checks for exact operations and reserve the larger model for uncertain revisions.

## Product references

- [Figma, Code to canvas](https://developers.figma.com/docs/figma-mcp-server/code-to-canvas/) shows how an implemented flow can return to a design surface for review and iteration.
- [Canva, Design Editing API](https://www.canva.dev/docs/apps/design-guidelines/design-editing-api/) describes direct element manipulation, whole-design changes and undo.
- [Linear, Project milestones](https://linear.app/docs/project-milestones) connects work items to progress that can be inspected at project level.
