---
license: apache-2.0
library_name: mlx
base_model:
- mlx-community/Qwen3-4B-Instruct-2507-4bit
- mlx-community/Qwen3-0.6B-4bit
---
# Tackhammer local runtime

This bundle uses the same paths as the [Tackhammer app](https://github.com/dmikey/tackhammer).
The unmodified MLX community Qwen3 4-bit checkpoints live under model and model-fast. Static embeddings come from minishlab/potion-base-8M. Experimental low-rank adapters target the small checkpoint. They cover exact edits, chat, code, Python repair routing and tool selection, plus focused web edits, including two versions each for code and tools. Use the app loader for dynamic composition. Training uses small synthetic datasets. Verify every proposed edit.

## Attribution

The [4B](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit) and [0.6B](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit) weights retain the Apache 2.0 license. See the original model cards inside both folders. Tackhammer adapters use Apache 2.0. [Potion Base 8M](https://huggingface.co/minishlab/potion-base-8M) remains under MIT terms in POTION-LICENSE.

## Repair operator adapter

The rank-8 adapter under workbench/lora-repair selects an operation from a fixed vocabulary for Python issue titles. It does not generate an entire function. It was trained on synthetic prompts using MLX on M1 and is experimental. The app accepts only narrow, independently checked cases for patch preview. The SWE-bench runner also evaluates a broader set of operators and a 4B fallback. See the [evaluation guide](https://github.com/dmikey/tackhammer/tree/main/workbench/swe).

## Web edits

The [web adapter](https://huggingface.co/dmikey/tackhammer/tree/110812e9926b3a82d50dcadba7315806bda0a3b8/workbench/lora-web/adapter) uses rank 8 on the final eight layers of the Qwen3 0.6B checkpoint. The weights are 2,364,381 bytes. SHA-256 is `076976c70dac3ec99c72fb66a6823a00868437d2bc5f659616e7bb7c923c4565`. Training uses synthetic, single-line examples. See [training and evaluation](workbench/lora-web/README.md).
