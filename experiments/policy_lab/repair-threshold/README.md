# Repair routing and three development repairs

The combined directory pairs the earlier Qwen3 0.6B dispatch LoRA with a new five-output correction trained on its hidden states. It uses one model pass. The 24-step refresh of the LoRA itself in threshold scored 182/230 with 38/40 boundary decisions, then 188/230 with 37/40 after correction. Keep it experimental.

Astra Medium supplied 54 matched training and 24 development examples contrasting caller checks, callee defects and insufficient evidence. residual_head.py --threshold uses 480 training rows and 124 development rows, counting the new development examples twice for parameter selection. The 230 synthetic routing decisions include the 40 boundaries. The other 20 are reported separately. These are repeatedly used development benchmarks. The new package loses two of those separate checks, so there is no default switch.

The three known SWE-bench Lite failures are targeted development work. contract_extensions.py supplies narrow source transformations for header offsets, working directory checks and structured exception equality. These use source identifiers and issue cues and the local Impulse ranker. Hosted Impulse was unavailable. Do not extrapolate these results to unseen issues or attribute them to adapter training. The prior adapter also reproduces these edits with the updated repair logic.

Run verify.py with NumPy from this directory to check batch hashes, patch equality, baseline failures, VM results, and routing scores. new3, retry14 and new29 contain the original graded patches. paired directories contain candidate reproductions. The verifier records label changes between cached and live inference separately from changes to correctness.
