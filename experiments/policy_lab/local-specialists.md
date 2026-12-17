# Local specialists and retrieval

These are development checks on one M1. The weights and reference index remain local. No release or hosted inference is implied.

## Intent and retrieval

The existing follow-up detector uses cached embeddings, a local decision tree and structural features. The reference route has a separate contrastive intent check. It masks candidate subjects, compares the surrounding words against positive and negative examples, and looks up up to three likely titles. When several titles compete, the last two eligible turns have to distinguish the leading article with a minimum score and margin. Otherwise the route abstains. Explicit /wiki requests bypass intent gating.

The [Simple English Wikipedia dump](https://dumps.wikimedia.org/simplewiki/latest/) dated 20261201 had SHA-1 45d9dbd784f43f9d046787f218cc9adb7cac0e1b. The locally built SQLite database contains 272,235 condensed leads with article links, FTS5 and 256-dimensional signed byte vectors. The build took 131.42 seconds with 103,890,944 bytes peak RSS. Database size was 212,467,712 bytes. Each search cache holds up to 48 entries. A warm replay of 19 prompts repeated ten times measured 0.37 ms median and 0.62 ms p95 for routing and retrieval. These figures exclude generation and cold startup. The article text is adapted from Simple English Wikipedia contributors under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

## Adapter checks

- Qwen3.5 voice training used 128 pairs per model, including 32 reference examples and 24 original creative and art prompts. The 0.8B voice adapter missed a conversational correction at three scales. Only the image palette blend uses it. A 4B trial passed the correction and two-line poem checks. These are examples, not a general quality score.
- The palette adapter used 38 text examples derived from measured features of 19 artworks and eight art prompts. Five related artworks were set aside. See [source credits](art_sources.json) and [M1 measurements](art_timings.csv). The 24 works span 2023–2026 from one source. Median feature extraction after decoding was 13.79 microseconds at 64 pixels versus 401.896 at 256 pixels. This experiment did not train diffusion weights.
- Impulse session fac07e62-19f5-4028-b115-55afddef168e used 100 synthetic routing examples. False voice activations were 16.67% versus 8.33% for the baseline. The candidate was rejected. The separate timing session 307c98c5-c638-463c-b9da-f4c22f96490b failed before execution.
- The Qwen3 0.6B multilingual adapter trained for 120 steps from 480 generated records with 160 validation records. On six held-out expression edits per language it matched 29/30 expected lines versus 2/30 without the adapter. The Rust miss dropped an operator, which the structural check rejects. The same six expressions are repeated across five languages. This measures narrow operator substitutions only. See [paired outputs](polyglot_probe.jsonl). No repository-level result is implied.
