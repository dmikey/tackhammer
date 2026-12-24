# Research decision experiments

These are offline probes. The production browser never loads these weights. An action label grants no permissions. The replay uses synthetic observations, including authorized read-only delegation and permission withdrawal. It does not run live delegates or measure factual knowledge.

Use a fresh output directory on a volume with free space. Set MODEL to the local MLX Qwen 3.5 0.8B 4-bit directory and RUN to the chosen output directory. Use the MLX environment with mlx-lm 0.32.2.

```sh
export HF_HUB_OFFLINE=1
python3 research_policy.py "$RUN"
python3 research_eval.py "$RUN" "$MODEL"
python3 -m mlx_lm.lora --train --model "$MODEL" --data "$RUN" --adapter-path "$RUN/candidate" --num-layers 4 --mask-prompt --batch-size 2 --iters 150 --learning-rate 0.00015 --max-seq-length 256 --steps-per-report 10 --steps-per-eval 75 --val-batches 4 --save-every 75
python3 research_eval.py "$RUN" "$MODEL" "$RUN/candidate"
python3 research_outcomes.py "$RUN/base-results.jsonl" "$RUN/candidate-results.jsonl"
mkdir -p "$RUN/balanced"
python3 research_head.py "$RUN/balanced" "$MODEL"
python3 research_outcomes.py "$RUN/balanced/rank8-results.jsonl"
python3 research_transfer.py "$RUN/balanced" "$MODEL"
```

The 1,620 training examples contain permutations. The 150-step pilot samples only 300 rows. The rank-eight head uses one phrasing per state and topic (540 rows). Validation reuses training patterns with different topics. Its accuracy is optimistic. The 60 decision cases use ten new phrasings across six domains. They became development cases during iteration. The separate 20-step transfer check includes four new workflows. Both replays score fixed observations independently and count a path only when all its steps match. Keep new evaluation prompts separate from feedback data.

The first supervised LoRA predicted stop throughout. The calibrated head improved action diversity, but missed reading an already located source in three transfer cases. Do not enable either candidate for automatic execution. Future runs should measure unnecessary lookups, skipped reads, premature completion, unauthorized actions, and grounded user-visible answers in the native app alongside action accuracy.
