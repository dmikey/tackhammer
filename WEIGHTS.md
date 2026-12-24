---
license: apache-2.0
library_name: mlx
base_model:
- mlx-community/Qwen3.5-0.8B-4bit
- mlx-community/Qwen3.5-2B-4bit
- mlx-community/Qwen3.5-4B-4bit
- mlx-community/Qwen3-4B-Instruct-2507-4bit
- mlx-community/Qwen3-0.6B-4bit
---
# Tackhammer local runtime

This bundle uses the same paths as the [Tackhammer app](https://github.com/dmikey/tackhammer).
Medium uses Qwen3.5 0.8B, 2B and 4B, and Heavy uses Qwen3.5 4B. The three MLX 4-bit checkpoints are in `model-q35/0.8B`, `model-q35/2B` and `model-q35/4B`. The portable `coding-model.json` includes the original revisions and SHA-256 digests. Run Tackhammer’s `setup_models.py` during source setup. Inference runs locally.

Lite and compatible specialists retain the Qwen3 weights under `model-fast` and `model`. The intent and line adapters target Qwen3 0.6B. The 4B web and tools adapters target Qwen3 4B. Use the app loader to select compatible adapters. These experimental adapters use synthetic training examples. Verify proposed edits.

The [Qwen3.5 0.8B](https://huggingface.co/mlx-community/Qwen3.5-0.8B-4bit/tree/da28692b5f139cb0ec58a356b437486b7dac7462), [Qwen3.5 2B](https://huggingface.co/mlx-community/Qwen3.5-2B-4bit/tree/674aaa7240b91e8012fcad5d791b7dfe5ba90207) and [Qwen3.5 4B](https://huggingface.co/mlx-community/Qwen3.5-4B-4bit/tree/0e7ffd5c629ef7719d4cbc04069232580bfa9d9c) files are unmodified MLX community quantizations of Qwen models under Apache 2.0.

## Attribution

The [4B](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit) and [0.6B](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit) weights retain the Apache 2.0 license. See the original model cards inside both folders. Tackhammer adapters use Apache 2.0. [Potion Base 8M](https://huggingface.co/minishlab/potion-base-8M) remains under MIT terms in POTION-LICENSE.

## Repair operator adapter

The rank-8 adapter under workbench/lora-repair selects an operation from a fixed vocabulary for Python issue titles. It does not generate an entire function. It was trained on synthetic prompts using MLX on M1 and is experimental. The app accepts only narrow, independently checked cases for patch preview. The SWE-bench runner also evaluates a broader set of operators and a 4B fallback. See the [evaluation guide](https://github.com/dmikey/tackhammer/tree/main/workbench/swe).

## Web edits

The [web adapter](https://huggingface.co/dmikey/tackhammer/tree/110812e9926b3a82d50dcadba7315806bda0a3b8/workbench/lora-web/adapter) uses rank 8 on the final eight layers of the Qwen3 0.6B checkpoint. The weights are 2,364,381 bytes. SHA-256 is `076976c70dac3ec99c72fb66a6823a00868437d2bc5f659616e7bb7c923c4565`. Training uses synthetic, single-line examples. See [training and evaluation](workbench/lora-web/README.md).
