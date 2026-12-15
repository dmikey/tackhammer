# Metal inference follow-up

## Verified prefix reuse

The experimental stream prefill retains one compressed prompt cache in memory. It reuses complete 128-token blocks shared with the next prompt, with the same model instance, precision and caller-supplied revision. At least one token is left for fresh logits. Use an opaque session ID and adapter or weight revision in the key. Drop the cache on a model switch, session reset and idle path. A retained cache is limited to 128 MiB. The live request can still use more KV memory.

A Qwen3 4B M1 trial compared fresh and reused prefill on the same repeated source prompts, with 312–543 total prompt tokens and 256–512 reused tokens. All eight paired greedy token sequences matched, including the two uncached starting pairs. On the six reuse pairs, median time to the first token was 285 ms compared with 2,006 ms. Peak MLX active memory recorded on those pairs was 2,374 MB with reuse and 2,421 MB with fresh prefill. The largest retained cache measured 45.1 MB. This trial kept the model loaded and used short outputs. It does not estimate latency on cold loads, long generations or changed context.

```sh
.venv/bin/python -m unittest tests.test_prefix
.venv/bin/python -m experiments.metal_next_bench_prefix
```

The benchmark runs bounded stream prefill with short serial greedy continuations so it can check exact equality. The sample output is in metal_next_prefix_results.jsonl.

## Distilled draft acceptance target

The installed 4B and 0.6B models have byte-identical tokenizer files. The installed MLX-LM provides a native draft-model baseline. A draft LoRA trained on local 4B continuations can be evaluated independently from the full test-time hidden-state draft architecture described in EAGLE-3. The prototype above does not train weights. [MLX-LM draft generation](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/generate.py) · [EAGLE-3 paper](https://arxiv.org/abs/2503.01840)

The saved M1 timing tables give a rough threshold for accepting a second model into the hot path. For a draft width of three at 304 context tokens with FP16 compute and 8-bit KV, the observed 4B single-token step was 50.594 ms, the 0.6B step 11.982 ms and a four-position 4B verification step 65.719 ms. The simple non-overlapping budget requires an average of 1.009 accepted draft tokens per three-token block to break even or 1.411 for a 20% gain. These are calibration estimates. A full paired latency and memory trial must account for draft prefill, rollback, model residency and contention.

```sh
.venv/bin/python -m experiments.metal_next_budget
```

For Impulse, record synchronized accept counts and elapsed time for each attempted width on repeated-turn sessions, with one split per conversation instead of per-token shuffling. Include target/draft residency, available working set and usable prefix length. Train the policy against observed milliseconds per committed token, with exact greedy parity, quality on held-out tasks, and a joint-model memory cap enforced by the benchmark. Allow width zero to skip an unprofitable draft. The existing Impulse prefix predictor remains useful as the no-second-model control. A true distilled drafter and its measured gain are still open.
