# M1 policy experiment audit

This CPU-only analysis reads the existing six paired repair trials and six attention shapes. It does not change runtime policy, model weights, or SWE-bench predictions. Run these commands from `experiments/policy_lab` to reproduce the analysis.

```sh
python3 -B -m unittest test_audit_receipts
python3 -B audit_receipts.py
```

[The saved report](policy_audit.json) records the inputs by SHA-256. The original hardware and replay records were already on disk when the audit began. These hashes identify the files at audit time. The original probes do not certify the exact versions of the dependencies used to generate them.

## Agent experiments

| Measurement | Base | Adaptive |
|---|---:|---:|
| Solved synthetic tasks | 0/6 | 3/6 |
| Coordinator calls | 6 | 9 |
| Specialist calls | 0 | 3 |
| Candidate VM checks | 0 | 3 |
| Source lines shown in initial views | 197 | 119 |
| Total prompt tokens across calls | 1,914 | 2,178 |
| Generated tokens | 47 | 78 |
| Reported prefix tokens reused | 0 | 471 |
| Summed elapsed seconds | 10.00 | 15.14 |
| Peak MLX bytes | 648,333,194 | 688,038,420 |

- **Composition and delegation.** The collections adapter supplied two passing candidates and the bounds adapter supplied one. All were serial specialist calls. The coordinator supplied no candidate that reached a VM check in either arm. Each trial was given the target line. The exact paired sign test gives p = 0.25, so this small experiment does not establish general superiority. The results do not measure independent agents working in parallel.
- **Retry budget.** Three adaptive trials used a second coordinator call. None recovered. The adaptive arm took 51.4% longer with 6.1% higher MLX peak. Every successful case incurred a candidate VM check, unlike the base trials. The timing difference combines inference and verification costs.
- **Patch ranking.** No original trial checked multiple candidates. A separate synthetic challenge reversed the order of each of 12 manually labelled pairs. In three pairs the heuristic consistently ranked the correct edit first. In nine the choice depended on input order. Static ranking has insufficient discrimination to choose a winner without tests.
- **Context compression.** Visible source dropped 39.6%, but total prompt tokens rose 13.8% with the additional calls. A separate localization check used the saved Impulse router on six rotations of one synthetic file with ten distractor functions. Ground-truth line numbers were withheld until scoring. Both the ranked context and a simple centered window retained the target in all 36 views at both 9 and 22 lines. The first 9 lines retained it in 6/36 views. These are repeated layouts of six short functions, not 36 independent problems.

## Hardware and resource experiments

- **Model selection and KV allocation.** The replay capped available memory at 1,800 MiB, so it exercised only the 0.8B base. One pair ran at elevated pressure. The adaptive policy disabled delegation and cache retention for that pair. A separate 144-combination policy grid produced 88 deferrals, 48 small-model choices and 8 large-model choices. Those decisions were simulated. No 4B inference or measured memory savings can be inferred from this grid.
- **Quantization.** Eight-bit packed KV including group overhead used 46.875% fewer storage bytes than FP16 and stayed within the 0.02 maximum absolute attention error budget on all six tested shapes. Four-bit KV met the same budget on two. This tests KV precision only. A weight comparison requires matched checkpoints.
- **Metal.** Choosing the compact kernel using only the other head count at the same context length beat the FP16 median on five shapes. At 32 heads and 127 tokens it took 2.09 times the fastest compact median. The transfer comparison uses one calibration run on the tested Qwen3 layout. Kernel timings need repeat measurement in the target architecture and end-to-end latency checks before promotion.

## Promotion decision

Keep these policies experimental. A useful follow-up would compare specialist-first verification against always running the coordinator, with the same cold/warm schedule, complete proposal logs, and previously unused tasks. Record timing for all calls, candidate scores before verification, memory pressure, and energy. The current receipts contain time to first token for only the three specialist calls and no power measurements.
