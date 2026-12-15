# Focused Python edit experiment on M1

Two rank-8 LoRAs were trained on the same local Qwen3 0.6B model. Neither is enabled for automatic edits. The study uses synthetic examples and no SWE-bench task text, solutions or test feedback.

| Candidate | Training examples | Updates | Correct edits / 24 | Correct SKIP / 24 | Decode seconds for 48 prompts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bare | 0 | 0 | 0 | 0 | 8.38 |
| Focus | 320 | 180 | 24 | 4 | 5.69 |
| Cautious | 416 | 220 | 19 | 21 | 4.52 |

The scorer accepts a single Python line matching the expected syntax tree, or SKIP. Bare Qwen often wrote an explanation first. Zero here measures protocol compliance combined with edit correctness. Timings include prefill and generation in a fixed order and exclude initial model load and adapter switching. Differences in response length affect these numbers.

The initial 38 development prompts exposed six missed deferrals in eight harder cases. Cautious added 96 unrelated or no-change examples and trained longer. The fresh 48 prompts pair eight operations with eight no-change requests for each of three new identifiers. No exact training prompts overlap, but code shapes are familiar. Three false edits all sorted a list in response to a request to sort somewhere else. Five requested edits were skipped. This limits automatic use. The paired results are diagnostic and provide no evidence of improved repository-level performance.

## Local reproduction

From m1-decode with MLX and model-fast available, use a new directory for a fresh run. The original local weights are under workbench/swe/experiments/{focus32,focus33}/adapter and excluded from Git.

```sh
export PYTHONPATH="$PWD:$PWD/workbench"
study=$(mktemp -d)
python workbench/swe/focus_adapter.py build "$study/focus32"
python workbench/swe/focus_adapter.py cautious "$study/focus33"
for variant in focus32 focus33; do
    python -m mlx_lm lora -c "$study/$variant/train.yaml"
done
python workbench/swe/focus_adapter.py paired "$study/focus32"
```

Weights SHA-256

- Focus af885b727f18a3ffee2d176efbae48eb0b4a006dbdc8232d5605ec97d00b3d9a
- Cautious 307b4bee0914ed5df4252f59346af7ec6390ba702348c2b9df713cb0a35012d9
