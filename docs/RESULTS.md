# Apple M1 · 16 GB · Qwen3 4-bit

Warm greedy decode, up to 64 generated tokens. Each case column is tokens per second after the first token. Aggregate divides total decoded tokens by total decode time. Exact matches compare full generated token sequences against serial in the same round. Small timing differences can reflect machine load.

## 4B Instruct · one round 

| Mode | Aggregate tok/s | Median first token (ms) | Exact matches | Chat | Story | Code | Data | Edit | Copy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| serial | 17.34 | 240 | 6/6 | 19.2 | 17.18 | 16.38 | 17.19 | 16.87 | 17.43 |
| adaptive | 23.97 | 268 | 5/6 | 19.29 | 16.75 | 16.69 | 20.7 | 51.52 | 89.54 |
| margin | 24.66 | 259 | 5/6 | 19.94 | 17.51 | 17.57 | 20.6 | 51.29 | 90.05 |
| rule | 23.28 | 251 | 6/6 | 19.49 | 16.99 | 17.92 | 18.16 | 47.4 | 64.38 |

## 0.6B · two rounds 

| Mode | Aggregate tok/s | Median first token (ms) | Exact matches | Chat | Story | Code | Data | Edit | Copy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| serial | 92.09 | 56 | 12/12 | 97.15 | 86.28 | 87.9 | 96.57 | 89.39 | 96.62 |
| adaptive | 117.12 | 62 | 8/12 | 88.97 | 88.63 | 86.35 | 121.51 | 157.48 | 392.61 |
| margin | 118.73 | 52 | 10/12 | 96.91 | 87.5 | 86.41 | 118.74 | 158.21 | 404.8 |
| rule | 111.98 | 59 | 10/12 | 99.55 | 84.79 | 68.81 | 123.63 | 163.47 | 332.7 |

The default margin is a local change to the Impulse tree threshold. Adaptive is the original zero cutoff and verifies every available draft. Impulse reported a failed delivery check. See README.md for the recovered artifacts, training data split, and caveats.
