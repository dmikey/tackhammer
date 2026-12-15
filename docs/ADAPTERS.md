# Small-model adapter assembly

The decoder can switch a single MLX-format LoRA at a time without reloading the 4-bit base. Start `./chat --fast` for Qwen3 0.6B, then enter `/adapter /absolute/path/to/adapter`. Switch with another `/adapter` command or use `/base` to restore the unmodified model. Each successful switch clears chat history. For startup use `./chat --fast --adapter /absolute/path/to/adapter`. No trained adapters are bundled.

Use adapters for the exact base checkpoint. The loader verifies layer names and tensor dimensions, which cannot establish checkpoint identity. The expected files are adapter_config.json with lora_parameters.rank and lora_parameters.scale, and adapters.safetensors containing pairs of lora_a and lora_b for quantized linear projections inside model.layers. Full fine-tunes, embeddings, DoRA, simultaneous adapter mixing and the experimental --fuse option are unsupported here. The scale convention is MLX's. The decoder converts matrices to the projection's scale dtype.

The smoke test `.venv/bin/python -m experiments.check_assembly` creates temporary rank-8 matrices on the last eight query and value projections. It checks a real logit change, rejects an invalid replacement, checks a zero update, restores the base, and checks compressed cache rollback. This tests switching, not task learning.

## First specialist experiment

Start with literal edits. On the fresh suite the small base reformatted a record and left West unchanged when asked to replace west with east. The 4B base performed the edit. Generate examples with deterministic targets for delimiter preservation, casing, numeric replacements and exact multi-line edits. Hold out template families and replacement strings. Score exact output, untouched-field preservation and latency, including negative examples requiring no change. Avoid measuring short truncated outputs as if they were full answers.

For a trained adapter use the [MLX-LM QLoRA workflow](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/LORA.md). The current Impulse connector does not advertise direct Qwen adapter training and export. An Impulse tabular router could later use request length, repeated spans, structured fields, edit verbs and prior measured task success to choose the base, a specialist, or a 4B fallback. That routing model needs separate outcome data across the same tasks, not the current prefix-length labels. No per-token calls to Impulse are necessary.
