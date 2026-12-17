# Local server diagnostics

This Qwen3 0.6B rank-8 adapter classifies server problems into six advisory categories. The advice does not execute commands. The project agent checks permissions separately.

From the workbench, point P at a Python with MLX LM, rt at the built Runtime and roles at an empty experiment directory. Set PYTHONPATH to the workbench, its parent and the runtime. Run the following on Apple Silicon.

```sh
lab=../experiments/policy_lab
export rt roles
"$P" "$lab/server_training.py"
"$P" -m mlx_lm.lora --config "$roles/server-ops/run.yaml"
"$P" "$lab/check_server.py"
```

After packaging, run server_holdout.py with the candidate Runtime as rt. It calls the shared specialist loader. The adapter directory is a local build asset and the inventory checks its hashes.

The second run used 2,080 synthetic training examples and 240 batches of four. The frozen 48 checks vary six symptom descriptions across eight runtime names. We expanded training after observing two errors, so 48/48 measures regression coverage. The separate 24 questions scored 22/24. Waiting for active requests on shutdown and a socket that hangs were misclassified. Neither suite measures repair success.

Run test_server_ops with TACKHAMMER_GUEST pointing to a signed ImpulseGuest and the offline language packs cached. The VM serves a snapshot using PORT and HOST. The host maps a random loopback URL to the guest's HTTP listener for ten minutes. Use relative asset paths. GET only, up to 2 MiB per response. No WebSockets, remote package downloads or automatic reload. Use /serve 3000 to refresh a project that honors PORT and /stop-preview to stop.

Use /versions for saved artifact revisions and /log for Git history. /commit followed by a subject commits only staged changes in the open repository. Projects with Git hooks should use Git directly.
