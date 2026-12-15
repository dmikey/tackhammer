"""Measure removed prefill work and verify exact greedy output on this Mac."""

import argparse
import json
import statistics
import time
from pathlib import Path

from inference.collect import encode, load, mx
from inference.metal_next_prefix import ReuseStream
from inference.planner import Plan

ROOT = Path(__file__).resolve().parents[1]


def cases(size=12):
    code = "\n".join(
        f"def step_{i}(value):\n    return value + {i} if value >= 0 else -value"
        for i in range(size)
    )
    prompt = [
        dict(role="system", content="Answer with a single integer."),
        dict(role="user", content=f"Use the following Python source:\n```python\n{code}\n```\n"
             "Evaluate step_4(9)."),
        dict(role="assistant", content="13"),
    ]
    for query in (
        "Evaluate step_6(3).",
        "Evaluate step_9(-3).",
        "Evaluate step_10(7).",
        "Evaluate step_11(6).",
    ):
        yield [*prompt, dict(role="user", content=query)]


def run(model, tok, ids, strategy, is_small):
    mx.reset_peak_memory()
    began = time.perf_counter()
    plan = Plan(is_small, ids, "stream")
    first, cache, reused, key = strategy.prefill(model, ids, plan, revision="benchmark-base")
    prefill_ms = (time.perf_counter() - began) * 1000
    tokens = [first]
    for _ in range(7):
        if tokens[-1] in tok.eos_token_ids:
            break
        logits = model(mx.array([[tokens[-1]]]), cache=cache)
        tokens.append(mx.argmax(logits[:, -1], axis=-1).item())
    strategy.retain(key, ids, cache)
    return dict(ms=prefill_ms, tokens=tokens, reused=reused, peak=mx.get_peak_memory(),
                retained=sum(layer.nbytes for layer in strategy.prefix.cache or ()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--small", action="store_true")
    parser.add_argument("--cache-mib", type=int, default=64)
    parser.add_argument("--sizes", type=int, nargs="+", default=[12,22,42])
    args = parser.parse_args()
    model, tok = load(str(ROOT / ("model-fast" if args.small else "model")))
    warm, cold = ReuseStream(args.cache_mib*1024**2), ReuseStream(retain_bytes=0)
    pairs = []
    sizes = args.sizes
    for size in sizes:
        for i, messages in enumerate(cases(size)):
            ids = encode(tok, messages)
            strategies = (warm,cold) if i % 2 else (cold,warm)
            two = {name:run(model,tok,ids,strategy,args.small)
                   for strategy in strategies for name in ["warm" if strategy is warm else "cold"]}
            assert two["warm"]["tokens"] == two["cold"]["tokens"], two
            assert two["warm"]["retained"] <= args.cache_mib*1024**2
            item = dict(size=size, prompt_tokens=len(ids), **two)
            if two["warm"]["reused"]:
                pairs.append(item)
            print(json.dumps(item), flush=True)
        warm.prefix.clear()
    assert pairs, "No matched prefix blocks were reused"
    print(json.dumps(dict(summary=True, model="Qwen3 0.6B" if args.small else "Qwen3 4B",
        pairs=len(pairs), warm_ms=statistics.median(r["warm"]["ms"] for r in pairs),
        cold_ms=statistics.median(r["cold"]["ms"] for r in pairs),
        peak_mb=max(r["warm"]["peak"] for r in pairs)/1e6,
        cold_peak_mb=max(r["cold"]["peak"] for r in pairs)/1e6,
        retained_mb=max(r["warm"]["retained"] for r in pairs)/1e6)), flush=True)


if __name__ == "__main__":
    main()
