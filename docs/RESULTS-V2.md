# M1 precision and cache results

Warm local inference. Each six-prompt suite contains chat, fiction, code, data, edits and copying. Decode throughput pools generated tokens after the first, excluding prefill. TTFT includes tokenization, planning, precision changes and prefill. Total includes these plus decode. Timing excludes the separate retrieval probe. Memory and exact token comparisons include it when present. Peak is the largest per-request MLX allocation peak, live is active MLX memory at the end of generation, and KV is allocated cache capacity. These are decimal MB, not process RSS. The baseline is the previous margin launcher. All new modes share bounded prefill and smaller cache allocation steps.

## Original suite, 64 tokens plus retrieval

### 0.6B, two rounds

| Mode | Decode tok/s | Median TTFT ms | Total s per round | Peak MB | Mean live MB | Mean KV MB | Same IDs |
|---|---:|---:|---:|---:|---:|---:|---:|
| margin | 130.71 | 64 | 3.49 | 957.4 | 378.6 | 41.9 | 14/14 |
| joint | 127.82 | 51 | 3.47 | 515.7 | 365.2 | 29.3 | 12/14 |
| compact | 107.38 | 47 | 4.01 | 515.7 | 351.6 | 15.5 | 6/14 |
| fixed-1-16-7 | 130.29 | 45 | 3.35 | 515.7 | 365.6 | 28.9 | 12/14 |
| fixed-1-16-1 | 121.69 | 46 | 3.57 | 515.7 | 365.1 | 29.4 | 12/14 |

The expected retrieval value was 3272. The following responses contained it.

- margin — 2/2
- joint — 2/2
- compact — 2/2
- fixed-1-16-7 — 2/2
- fixed-1-16-1 — 2/2

Draft lengths and request formats used by the learned modes

- joint — 14 × FP16/KV16. Draft counts by length {0: 340, 1: 60, 3: 110, 7: 40}
- compact — 14 × FP16/KV8. Draft counts by length {0: 346, 1: 72, 3: 104, 7: 44}

### 4B, one round

| Mode | Decode tok/s | Median TTFT ms | Total s per round | Peak MB | Mean live MB | Mean KV MB | Same IDs |
|---|---:|---:|---:|---:|---:|---:|---:|
| margin | 23.76 | 296 | 19.71 | 2928.1 | 2319.9 | 53.9 | 7/7 |
| joint | 21.87 | 276 | 20.70 | 2470.5 | 2303.8 | 37.5 | 6/7 |
| compact | 21.30 | 266 | 20.94 | 2470.5 | 2286.0 | 19.8 | 5/7 |
| fixed-0-16-7 | 22.17 | 300 | 21.10 | 2470.5 | 2303.5 | 37.2 | 6/7 |
| fixed-1-16-7 | 22.54 | 232 | 19.77 | 2470.5 | 2303.8 | 37.2 | 6/7 |

The expected retrieval value was 3272. The following responses contained it.

- margin — 1/1
- joint — 1/1
- compact — 1/1
- fixed-0-16-7 — 1/1
- fixed-1-16-7 — 1/1

Draft lengths and request formats used by the learned modes

- joint — 5 × BF16/KV16, 2 × FP16/KV16. Draft counts by length {0: 185, 1: 31, 3: 45, 7: 15}
- compact — 5 × BF16/KV8, 2 × FP16/KV8. Draft counts by length {0: 185, 1: 24, 3: 16, 7: 45}

## Fresh prompts, 48 tokens

### 0.6B, two rounds

| Mode | Decode tok/s | Median TTFT ms | Total s per round | Peak MB | Mean live MB | Mean KV MB | Same IDs |
|---|---:|---:|---:|---:|---:|---:|---:|
| margin | 112.88 | 63 | 2.93 | 639.2 | 370.7 | 34.1 | 12/12 |
| boost | 123.73 | 52 | 2.59 | 437.9 | 354.5 | 18.1 | 8/12 |
| fixed-1-16-7 | 116.83 | 47 | 2.72 | 437.9 | 354.8 | 17.9 | 8/12 |

Draft lengths and request formats used by the learned modes

- boost — 12 × FP16/KV16. Draft counts by length {0: 320, 1: 10, 3: 42, 6: 2, 7: 34}

### 4B, one round

| Mode | Decode tok/s | Median TTFT ms | Total s per round | Peak MB | Mean live MB | Mean KV MB | Same IDs |
|---|---:|---:|---:|---:|---:|---:|---:|
| margin | 22.61 | 298 | 15.50 | 2667.4 | 2303.0 | 37.7 | 6/6 |
| boost | 22.57 | 256 | 15.10 | 2395.1 | 2287.7 | 21.7 | 5/6 |
| fixed-1-16-7 | 22.26 | 225 | 14.98 | 2391.2 | 2287.4 | 21.5 | 4/6 |

Draft lengths and request formats used by the learned modes

- boost — 5 × BF16/KV16, 1 × FP16/KV16. Draft counts by length {0: 157, 1: 6, 2: 1, 3: 19, 6: 2, 7: 19}

## Memory-first comparison, 48 tokens plus retrieval

### 0.6B, two rounds

| Mode | Decode tok/s | Median TTFT ms | Total s per round | Peak MB | Mean live MB | Mean KV MB | Same IDs |
|---|---:|---:|---:|---:|---:|---:|---:|
| margin | 89.17 | 94 | 3.99 | 957.4 | 377.9 | 41.9 | 14/14 |
| compact | 80.64 | 65 | 4.21 | 515.7 | 351.7 | 15.5 | 8/14 |
| stream | 84.01 | 73 | 4.07 | 456.7 | 350.9 | 13.9 | 8/14 |

The expected retrieval value was 3272. The following responses contained it.

- margin — 2/2
- compact — 2/2
- stream — 2/2

Draft lengths and request formats used by the learned modes

- compact — 14 × FP16/KV8. Draft counts by length {0: 288, 1: 50, 3: 76, 7: 28}
- stream — 14 × FP16/KV8. Draft counts by length {0: 334, 1: 16, 3: 32, 4: 4, 7: 42}

### 4B, one round

| Mode | Decode tok/s | Median TTFT ms | Total s per round | Peak MB | Mean live MB | Mean KV MB | Same IDs |
|---|---:|---:|---:|---:|---:|---:|---:|
| margin | 21.73 | 286 | 17.20 | 2928.1 | 2319.5 | 53.9 | 7/7 |
| compact | 19.78 | 283 | 18.18 | 2470.5 | 2285.5 | 19.7 | 5/7 |
| stream | 20.78 | 283 | 17.07 | 2394.7 | 2283.8 | 17.9 | 5/7 |

The expected retrieval value was 3272. The following responses contained it.

- margin — 1/1
- compact — 1/1
- stream — 1/1

Draft lengths and request formats used by the learned modes

- compact — 5 × BF16/KV8, 2 × FP16/KV8. Draft counts by length {0: 148, 1: 17, 3: 14, 7: 32}
- stream — 5 × BF16/KV8, 2 × FP16/KV8. Draft counts by length {0: 166, 1: 5, 3: 7, 4: 1, 6: 1, 7: 27}

