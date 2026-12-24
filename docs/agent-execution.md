# From a chat request to a verified result

A connection check proves that a provider has tools. It cannot finish a request to create work, train a model, or start a server. A reply like “go ahead” may select a pending goal. It never substitutes for authorization.

## What this build does

1. Before conversational routing, intent_plan.resolve checks the active thread and connected providers. Automatic mode can ask local Qwen for a bounded decision. Only user text supplies a task. Retrieved memory and tool output cannot introduce new actions.
2. Tracker plans go through the existing draft, critique, review and per-item confirmation path. The resolver can recover an explicit unattempted tracker plan across a short discovery exchange. After submission starts, only a saved checkpoint in the same pane can resume a partial batch.
3. intent_plan.run_steps sequences up to five explicit supported actions. A later step requires a verified result from its predecessor. Prose, previews awaiting navigation, denied calls and drafts cannot unlock another step.
4. autonomous_job.monitor binds status checks to a provider and run ID. The generic follower needs an unambiguous read-only status schema. The training adapter additionally checks a saved metrics file against a held-out result. A match checks consistency of two records from one service. It cannot establish independent accuracy.
5. A waiting result carries a scoped reference for a later status check. The model cannot turn a status check into a new submission. Normal approval, schema validation, tool digest and connection checks still apply.

## Recovery and context costs

The chat decoder shares 4,096 tokens between the prompt and reply. The host stores provider-bound job handles and confirmed tracker IDs in the conversation. They are available to routing without putting a full tool catalog or transcript into the model prompt. A question about ticket IDs checks saved receipts locally. Missing evidence establishes neither a permission denial nor that a remote ticket does not exist.

For training, the worker waits for a native atomic save before submitting. Until the service returns a handle, an interruption leaves an uncertain result. Once a handle arrives, the worker checkpoints it before polling. Generic monitored jobs also checkpoint their handle on receipt. On reopening an idle conversation, the app checks the latest interrupted turn in each pane in online Auto mode. It matches the current connection identity and attempts recovery once per turn in that process. The recovery path can discover tools, read status and check artifacts. It has no path to resubmit the prompt. User stops, changed connections, offline mode and missing handles prevent automatic continuation.

Use `make test-swift` for the disk round trip. The restart portion of `make test-harness` runs the real worker twice with a simulated host and MCP transport. It kills the first process after the handle checkpoint and checks that the replacement worker uses that same unpredictable ID exactly once for status and once for artifact verification. The native `--verify-background-search` check uses disposable chat history and makes public Google searches in online Auto mode.

## What survives an interruption

| Saved evidence | On restart |
| --- | --- |
| Turn in flight with no safe checkpoint | Keep the original goal and mark the outcome unknown. Never replay the prompt. |
| Approved tracker plan with a team, title and description per item | Match the connection and tool definition. Re-read confirmed IDs before proposing any remaining writes through normal permissions. |
| Tracker write started without a confirmed ID | Look for a single matching item by team, title, description and unique reference. Pause on missing or ambiguous evidence. Never retry the create. |
| Repeatable MCP read | Rediscover the same tool and check its digest, read hints, argument restrictions and permissions. |
| Monitored job | Read the saved handle and validate available evidence. |

The reference in the description is visible to the team and unique per step within a plan. A new plan has new references. This does not deduplicate independent requests. The host can answer progress questions from receipts. For discussion of an explicit resource key, it checks up to 32 same-pane turns for verified matches before loading embeddings. It preserves at most two older matches plus the two latest turns and extracts a bounded passage around the ID. Retrieved text supplies context only.

## What remains

| Gap | Change | Acceptance test |
| --- | --- | --- |
| A crash between remote acceptance and local acknowledgement can leave an uncertain submission | Reconcile through a provider idempotency key where supported. Extend pre-submit journaling beyond training. | Kill the worker before and after a write. Reconcile by provider lookup or stop as uncertain. Never blindly retry. |
| Most workflows still require explicit ordering | Let Qwen propose one next step from a short list of live tools, with typed inputs, completion conditions and a cost budget. Validate and authorize in the host. | Hold out providers, tool names and paraphrases. Measure verified completion and unauthorized side effects separately. |
| Unrecognized writes may have an unknown outcome | Add provider-supported idempotency keys or scoped reconciliation and explicit completion checks for each operation. | Drop the acknowledgement after a remote write. Require positive evidence before advancing. |
| A long step can outlive user intent | Consume corrections and cancellation between tool calls and invalidate superseded steps. | Change the destination while a draft is running. No write may reach the old destination. |
| Some results are merely observed | Add independent validators for each output type, including read-back of created resources and repeatable scoring on unseen data. | Inject stale results, mismatched IDs, missing artifacts and contradictory metrics. Require a precise blocker. |

## Upstream patterns

* [Pi agent loop](https://github.com/earendil-works/pi/blob/main/packages/agent/src/agent-loop.ts) separates continuation from starting a new turn and checks steering messages during execution.
* [Mini-SWE-Agent](https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/agents/default.py) records action results as observations for the next decision.
* [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) separates per-thread execution checkpoints from long-term stores.
* [Anthropic on long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents) describes tracking concrete end-to-end outcomes and leaving recoverable progress between runs.

* [Context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) motivates keeping compact working notes separate from raw observations.
* [Tool search](https://www.anthropic.com/engineering/advanced-tool-use) supports discovering relevant schemas on demand.

These are design references. The runtime uses the existing local worker and adds no framework dependency.

## Running the regression gate

Use `make test-harness` from the repository root on a Mac with the local model and embedding assets. For a staged build, set `HARNESS_RUNTIME` to the app’s `Contents/Resources/Runtime` folder and `PYTHON` to its `.venv/bin/python`. The runtime must contain the candidate code.

The fast checks cover routing, refusals, identity boundaries, reviews, stale results, and canceled jobs. The retrieval benchmark reports positives and unrelated prompts separately. The model replay uses local model decisions with simulated tool results. Tracker drafting is intercepted at the planner entry point, image review is denied, and the training provider uses synthetic status and artifact responses. This isolates routing regressions from network and service changes. Run actual provider acceptance checks separately.

For interactive searches, the Google path uses a separate nonpersistent WebKit view. An explicit Google request may use the preceding public user question. Private, cross-chat and attachment context are excluded. Search results are links, not confirmations of a factual claim. Ordinary browser actions still require the foreground browser and its approvals. Image revisions use the stored render brief to produce a new variation, without claiming pixel-level editing.
