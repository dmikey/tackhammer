# Apple M1 verification

The following results are separate evaluations. Their prompt distributions and latency scopes differ.

| Evaluation | Result |
|---|---|
| mini-SWE-agent software smoke | 3 of 3 exact edits with valid patches |
| Retrieval smoke | 3 of 3 keyword cases and 3 of 3 semantic-only paraphrases |
| Notebook and MCP | Single-cell patch preserved outputs and other cells; stdio initialize, listing, read, and traversal rejection passed |
| Git | Status, diff, log, reviewed apply, stale-preview rejection, and low-disk worktree checks passed |
| Agents | Three read-only agents completed and the final response cited the source |
| Session management | Mention, workspace isolation, rename, pin, archive, restore, deletion and retention tests passed |
| Web and VM | Approved Bing query returned links. GNU Bash 5.3 ran in a networkless Apple VM |

## Router

Impulse chat routing session 5cc2f92f-fcf3-43bf-802a-992717d53967 completed. It received 48 measured paired examples containing numeric features and quality deltas. The fitted tree added four exact answers on the service's 12 validation requests. On 24 local holdout requests from the same generated task families, 0.6B alone scored 6, 4B scored 13 and the policy scored 12 using 4B eight times. Policy replay median latency was 0.542 seconds versus 0.986 seconds for warm 4B. Median per-request peak MLX allocation was about 395 MB versus 2,330 MB.

Actual mixed inference told a different story. On 12 requests, the initial router took 18.08 seconds with seven swaps compared with 12.50 seconds for fixed 4B. The model-residency guard cut its time to 11.49 seconds in a second run, alongside an 11.32-second fixed-4B control. Both answered six correctly and made zero switches on that sequence. The guard recovered speed here by retaining 4B, so it did not realize per-request small-model memory savings on that run.

## Specialists and prefix reuse

On 12 generated held-out tasks, the conversation adapter improved strict arithmetic answer matches from 0 to 3. The tool adapter improved action-label matches from 1 to 7 on 12 new queries. Neither ships as the default chat path. Runtime switching retains the same small model object, replaces about 1.18 MB of active adapter matrices, and took approximately 7–12 ms in the isolated benchmark.

The Metal prefix prototype scored identical greedy output on eight paired checks. On six eligible follow-ups it reduced median first-token time from 2,006 ms to 285 ms, with up to 45.1 MB cache retained. This measures exact prefix reuse. It is independent of LoRA and Impulse routing. Studio integrates the same approach with a 64 MiB bound and a session/checkpoint/precision key.

General software repair accuracy, official SWE-bench scoring, production-grade tool routing and true LCM or consistency distillation are still open. Use the published Metal measurements and passing fixtures as engineering checks.

## Context optimization through Impulse

The separate retrieval experiment trained a pre-search gate with Impulse session c3dd1ab1-500e-4d2a-913f-dbdbf127740b. Its 30 rows contained numeric query features and top-1 quality differences. On a local 10-query, two-topic holdout, lexical search found 8, hybrid found 10, and the exported gate found 10 while vectorizing four queries. The gate missed one top result on the development data. Studio therefore only allows it to skip vectors when lexical search confirms the exact identifier in its top match. Explicit search always remains hybrid. These are controlled retrieval fixtures rather than coding-task scores.
