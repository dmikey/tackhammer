# Web editing on Apple Silicon

This is a narrow single-line edit specialist for shadcn/ui button variants, React boolean state and toggles, TanStack Query freshness and focus behavior, Tailwind and CSS alignment, and Node.js file encoding and directory creation. It does not cover the entire TanStack ecosystem or scaffold applications.

The selected-file path checks for one unambiguous target. Only an exact match to the independently derived replacement is accepted. A disagreement uses that deterministic replacement and labels the route accordingly. Ambiguous and unsupported requests continue through the existing editor. The checks are lexical, so review the full diff, especially for embedded code and custom components.

## Reproduce from the repository root

Run with the project's Python environment on Apple Silicon after provisioning the models. Training writes to the web adapter folder. Use a separate checkout to preserve an existing adapter.

```sh
python workbench/web_specialist.py
python -m mlx_lm lora --config workbench/lora-web/train.yaml
PYTHONPATH=. python workbench/web_bench.py
PYTHONPATH=. python workbench/web_smoke.py
```

The M1 run used 416 training rows, 104 validation rows, 200 updates, batch size 2 and a rank-8 LoRA on 590K parameters. The 208 held-out synthetic edits use different identifiers and wording within the same task templates. Exact means the stripped generated line matched the target before any fallback.

| Family | Base 0.6B | Web LoRA |
| --- | ---: | ---: |
| shadcn/ui | 18/48 | 38/48 |
| React | 5/24 | 24/24 |
| TanStack Query | 0/48 | 40/48 |
| Node.js | 15/24 | 16/24 |
| Tailwind CSS | 11/32 | 32/32 |
| CSS | 0/32 | 32/32 |
| Total | 49/208 | 182/208 |

One sequential run with shared weights gave 140.34 ms versus 132.89 ms median generation and 387.7 MB versus 391.6 MB peak MLX memory. This excludes model loading and the surrounding app. Output lengths differ. The mini-SWE-agent smoke run passed all 208 patch checks including 26 deterministic fallbacks. Because the fallback computes the same target, the smoke test checks routing and patch integrity only. Neither test measures general application quality or SWE-bench.

With request phrasing normalized before generation, the same weights produced exact matches on 208/208 development prompts and 48/48 additional synthetic variations without fallback. Run `workbench/web_transfer.py` from the runtime with the adapter installed to repeat this check. The second set varies wording, identifiers and duration values within the same supported edit families. These are scoped single-line tests.
