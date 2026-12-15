# Local mini-SWE-agent inference probe

This standalone experiment uses the installed Tackhammer runtime, mini-SWE-agent 2.4.6 and local MLX weights. It does not change the chat agent or an open project. It needs the cached Python toolchain and the signed Apple VM helper. From the repository root on Apple Silicon, run the following in a subshell.

```sh
(
  app="$HOME/Applications/Tackhammer.app"
  rt="$app/Contents/Resources/Runtime"
  export PYTHONPATH="$rt:$rt/workbench"
  export TACKHAMMER_GUEST="$app/Contents/MacOS/ImpulseGuest"
  "$rt/.venv/bin/python" -Bu experiments/agent_loop.py --compare
)
```

Use `--small` alone for a single 0.6B attempt. Each line is JSON. A failed attempt returns a nonzero status. The model chooses READ, WRITE or TEST. Changes stay in memory. Only TEST runs code, in an offline VM. The pytest fixture contains four assertions. The six-action and 120-second limits bound the experiment. The model sees the tests, so inspect the emitted source for correctness. Do not use this protocol to score untrusted submissions.

## M1 development observation

One warm-up followed by four trials with reuse off, on, on, off. Both settings use the same compressed stream decoder. Each trial starts with an empty prefix cache and can reuse matching prompt blocks between actions. Inference sums the three generate calls. Elapsed time includes the VM. Peak is MLX's process high-water mark across runs and excludes the guest.

| Prefix reuse | Correct patches | Mean inference | Mean elapsed |
| --- | ---: | ---: | ---: |
| Off | 2/2 | 3.81 s | 5.52 s |
| On | 2/2 | 3.11 s | 4.81 s |

Both settings produced the same fix. The final model call reused 128 tokens with caching enabled. MLX reported a 2.34 GB peak. The separate 0.6B base model attempt exhausted the action budget. Neither model used LoRA. This is one synthetic Python task. For broader evaluation, measure distinct unseen repairs, regressions, invalid actions, time to passing tests, and per-process peak memory on matched inputs.
