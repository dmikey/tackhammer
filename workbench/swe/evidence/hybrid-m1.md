# Native Qwen3.5 specialists on M1

Two rank-8 MLX LoRAs share the quantized Qwen3.5 0.8B coding base. The 4B checkpoint remains the general fallback. Impulse's saved block ranker (router.json) or a localized diagnostic supplies location evidence. The runtime considers one visible statement, checks its operation family against the goal, and checks the generated AST before returning a proposal to mini-SWE-agent. This covers a narrow subset of Python lines. It does not solve general repository localization.

## Training

Each run used eight layers, batch size two, seed 410, 160 steps and synthetic examples. Model selection used four validation batches. Collections used 256 training rows and step 160 (loss 0.169 versus 0.406 at 80). Bounds used 192 rows and step 80 (0.003 versus 0.028 at 160). No benchmark inputs or patches entered training. Each local adapter is 1,608,493 bytes. The weights remain local and the build can run without them.

With the workbench runtime on PYTHONPATH and a local MLX environment, run from workbench/swe. Set Q to the matching model directory, D to a new training folder, and ROOT to the runtime with coding-model.json.

```sh
python hybrid_train.py "$Q" "$D"
for kind in collections bounds; do
  python -m mlx_lm lora -c "$D/$kind/train.yaml"
done
python hybrid_train.py export "$D" "$Q" "$ROOT" collections 160
python hybrid_train.py export "$D" "$Q" "$ROOT" bounds 80
python hybrid_probe.py > probe.jsonl
```

## Diagnostic results

Warm model, fixed order, 48 requests per mode. All modes ran generation on all prompts. Accepted results were rescored with the final gate. The prompts share training structures and were used in routing development.

| Mode | Correct edits / 24 | Raw SKIP / 24 | Total s | Median first token ms | Peak MLX MB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bare | 1 | 0 | 8.47 | 93.1 | 620 |
| LoRA | 21 | 17 | 7.57 | 93.3 | 610 |
| LoRA with cache | 21 | 16 | 6.37 | 66.2 | 643 |

The cache hit 46/48 times. Token sequences matched uncached generation on 47/48. The mismatched deferral was filtered. The first gate admitted four false edits with cache. Requiring evidence for the operation eliminated those in replay. A second 12-request diagnostic exposed two more false edits on documentation and logging. After tightening scope, it accepted four of six correct changes and deferred on all six non-edits. These are development checks, not independent accuracy estimates.

Only a static 24-token instruction is reused. Model identity, adapter hash and scale protect reuse. No task text enters the retained prefix. Under memory pressure or below 512 MiB estimated headroom the specialist declines. Below 1 GiB the adapter can run without prefix caching. Each of two snapshots is capped at 28 MiB.

## SWE-bench Lite

The sample was fixed before prediction, one case per repository using the lowest SHA-256 of hybrid-m1-v1: plus instance ID. All 12 were previously part of the 300-case run. Run hybrid_replay.py with freeze, predict, then verify, each followed by the same empty-at-start output directory, with F pointing at the frozen Lite run. Use a separate output directory for each build. Predictions use the checkout and issue text. The offline guest sees evaluator tests only after predictions are sealed. Times are summed proposal seconds, excluding extraction and guest testing. Peak memory is MLX allocation, excluding VM and process overhead. Single passes on a shared Mac are sensitive to filesystem activity and run order.

| Build | Calls (small / large) | Proposal seconds | Peak MLX MB | Verified |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 10 / 23 | 118.575 | 2750 | 0/12 |
| Rejected warm 4B retry | 6 / 28 | 128.566 | 2744 | 0/12 |
| Release | 10 / 23 | 123.178 | 2750 | 0/12 |

Every run submitted the same four patches by digest. Sphinx failed after patching. Pytest and Flask had unmatched parameterized tests in the baseline. Requests had inconsistent baseline outcomes in the offline environment. Eight cases produced no patch. No native specialist was selected in these runs. There is no measured SWE improvement. Bundle signing overlapped the last run, so the 3.9% higher elapsed time cannot be attributed to the new policy alone. These results do not update the full Lite score. See hybrid-m1.json for timings, model calls, patch digests and outcomes.
