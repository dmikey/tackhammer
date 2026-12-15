# Tackhammer on M1 · 14 December 2026

Local synthetic experiments, one machine. These measurements do not establish general coding accuracy or an official SWE-bench result. All test prompts were constructed for this project. Raw JSONL measurements are in this directory and its parent. Execute benchmark scripts from the model directory using .venv/bin/python. Do not run GPU timing jobs concurrently. MLX peak excludes the WebView, OS, Python and VM.

## Repairs and verification

The read → mini-SWE-agent → reviewed patch → Git status → isolated Bash test loop in workbench/repair_bench.py uses disposable Git repos and an Apple VM, without mounting the host. The failing test runs before timing begins. The final test and the cold model load on the first task count toward wall time. No model output is executed on macOS. These tests compare the function outputs with fixed expectations. They are functional smoke checks and cannot detect arbitrary malicious solutions. The benchmark harness, unlike the interactive app, can approve writes to its disposable fixtures automatically.

| Local set | Passing | Evidence |
|---|---:|---|
| Shell development, original prompt | 2/6 | repair-results.jsonl |
| Same cases, retry with source before goal | 5/6 | repair-retry.jsonl |
| Same cases, preserve working inputs and consider boundaries | 6/6 | repair-focused.jsonl |
| Four subsequent shell cases | 3/4 | repair-unseen.jsonl |
| Python exact patches | 3/3 | software-final.jsonl |

The final shell development run took a median 2.07 s per task. All six used Qwen3 4B, one attempt each. The unseen last-argument task still returned the first argument. Shell checks use Bash in the guest. Python checks compare the applied source, without executing the Python project.

## Routing and LoRA

Impulse session 563e00b4-db35-4c1d-824f-0c8768cf0a0f received only 124 synthetic numeric rows (dataset 0a7b3361-3e5b-4d98-9b57-3750d063c931). Its terminal verdict was failed for missing required outputs. EES was skipped. The artifact listing contained a recoverable policy (c61e3187-b596-4a97-aba1-e692c494c6c7). Its contribution was tested locally, with no certification or deployment claim. File intent-policy.json is used only for search-topic prediction. No chat or code upload is needed for inference.

On workbench/routing_eval.py's separate 20 topic and 20 non-topic replies, always querying got 20/40, rules and semantic overrides got 30/40, and adding the policy got 38/40. Two missed topics were fastapi authentication and current gold prices. No false search prompts on this set. Warm median ~0.04 ms, first call ~76 ms. A memory-mapped embedding table cut the observed process high-water increase from 87.8 to about 30 MB. The earlier Impulse retrieval, model and draft policies remain separate. No continuous training on user history.

The local MLX tool adapter used 126 iterations. The prior version picked 16/30 actions, v2 picked 19/30. A 75/25 v2/v1 rank concatenation picked 20/30 on the same selection set (blend-results.txt). This one-example difference is uncertain. Only /assist uses that combination, only for allowlisted read-only actions and suggestions. The two active low-rank updates use 2,359,296 bytes total and share one 4-bit base. Adapter changes clear prefix state.

Code LoRA v2 trained for 175 iterations. Its task is to predict a single comparison operator or [OpenTelemetry attribute](https://opentelemetry.io/docs/specs/semconv/registry/attributes/http/), not an entire program. Exact token scores on 28 development prompts rose from 14 to 22. On 28 new prompts using four repeated threshold templates across six languages plus four telemetry examples, the adapter got 28/28, the unadapted 0.6B got 0/28 under strict output formatting. Median warm raw generation was 72 ms. This set is narrow and correlated. Automatic accepts only single-span changes with independent rule agreement. It bypasses the adapter when 4B is already resident. The actual preview and Git application matched 7/7 tiny examples in code-patches.jsonl with a median 146 ms including one cold call at 1.66 s. Includes Python, JavaScript, TypeScript, Ruby, Rust, Solidity and a Python telemetry key. No language compiler or broad repository benchmark is implied.

## Attention and precision

We used the [MLX Metal kernel interface](https://ml-explore.github.io/mlx/build/html/dev/custom_metal_kernels.html) and [FlashAttention's IO-aware approach](https://arxiv.org/abs/2205.14135) to design a direct byte-cache reader. It computes an online softmax in partitions, then combines partial results. This avoids expanding the full cache to FP16 for each single-token step, a limitation also discussed in [Apple cache research](https://arxiv.org/abs/2610.33076). This implementation uses affine 8-bit storage. It does not implement that paper's Polar codec.

- metal_attention.py tested two head counts, four cache lengths and four partition counts against MLX dequantization + SDPA. Maximum absolute error was 0.000244 on these synthetic vectors (metal-attention-quiet.jsonl).
- direct_bench.py used 32 generated tokens on three prompts. Two alternating-order rounds on 0.6B changed pooled decode from 81.36 to 96.83 tok/s and total time from 4.45 to 4.13 s. Peak MLX stayed around 483 MB. All six greedy sequences matched. A broader prefix-and-adapter check matched 11/16, so output can change. This is now automatic only for compatible 0.6B single-token FP16 attention with 128+ prior tokens. Standard attention handles other calls. On 4B, parity was only 1/3 and total time barely changed. Run direct_report.py direct-small.jsonl direct-large.jsonl for raw comparisons.
- science_bench.py compared prefill barriers and uniform 4-bit KV storage. Read job=kv4 as storage precision, since bits in each row describes the scheduler plan. For 0.6B the async schedule improved suite time 7.03 → 6.76 s but increased peak MLX 489 → 769 MB. KV4 reduced mean KV allocation 33.14 → 17.55 MB but matched 0/12 token sequences. Both experiments stay off. Runtime caps the MLX free allocator cache at 128 MiB and the single retained prompt cache at 64 MiB. Neither cap limits total memory.
- [KIVI](https://arxiv.org/abs/2402.02750) separates key and value quantization. [KVTuner](https://arxiv.org/abs/2502.04420) assesses layer sensitivity. A useful next experiment is testing these separately against complete repairs, with retrieval regressions vetoing promotion. [AWQ](https://arxiv.org/abs/2306.00978) motivates activation-based weight calibration with original high-precision weights. No re-quantization of the current 4-bit checkpoint was attempted.
- [SuffixDecoding](https://arxiv.org/abs/2411.04975) and [EfficientEdit](https://arxiv.org/abs/2506.02780) support benchmarking reuse in repetitive editing. Keep the Impulse scheduler's option to decline a draft. [Apple Silicon applicability research](https://arxiv.org/abs/2610.31479) shows why server speedups cannot be assumed on this device. No LCM or distilled draft model is claimed.
- [Long-context position effects](https://arxiv.org/abs/2307.03172) motivated explicit symbol lookup tests. On three 4B numeric key probes, reducing ~873 tokens to ~30 improved exact responses from 2/3 to 3/3, aggregate 13.07 to 1.05 s (science-large.jsonl current vs focused-large.jsonl). The prompt format and 10-token cutoff affected results. The final runtime can now answer a unique literal directly with a source citation.

## Action selection update

The hybrid selector uses explicit intent rules before tool LoRA fallback for /assist. In tool_selection_test.py, the rules matched 30/30 previously inspected examples and initially matched 26/27 additional hand-written cases. Adding extensionless project filenames brought the latter to 27/27. Both are regression sets now. The earlier 20/30 measures the adapter blend alone. These are selection counts, not execution success, model retraining, or independent accuracy estimates. The smoke tests cover approval boundaries and actual local tools. The [SWE-bench pilot](swe/README.md) reports repair outcomes separately.
