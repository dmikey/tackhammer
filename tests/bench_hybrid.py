"""Run with PYTHONPATH pointing to the desired workbench and runtime.

Use the same interpreter, model manifest and prompts on both revisions.
Run once per size (small or large). Use --check-cache on the candidate.
"""
import argparse
import json

from inference.metal_next_prefix import ReuseStream
import engine
from run import encode, generate, mx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('size', choices=('small', 'large'))
    parser.add_argument('--check-cache', action='store_true')
    args = parser.parse_args()
    model, tok = engine.resident(args.size == 'small', coding=True)
    if model.model_type != 'qwen3_5':
        raise RuntimeError('Missing local Qwen3.5 checkpoint')
    stream = ReuseStream(64 * 1024**2)

    def call(ids, tag, revision='demo'):
        mx.clear_cache()
        mx.reset_peak_memory()
        row = generate(model, tok, None, 'stream', 12, prompt_ids=ids,
                       prefix_stream=stream if revision else None,
                       prefix_revision=revision, stop_line='action')
        mx.synchronize()
        fields = ('prompt', 'prefix_reused', 'seconds', 'peak', 'ttft_ms', 'ids')
        print(json.dumps(dict(tag=tag, **{k: row[k] for k in fields},
                              active=mx.get_active_memory(), step=row.get('prefill_step'))))
        if args.check_cache:
            assert bool(row['prefix_reused']) == (tag in ('retry', 'repeat'))
            if stream.prefix.hybrid:
                layers = stream.prefix.hybrid[-1]
                assert sum(layer.nbytes for layer in layers) <= stream.prefix.retain_bytes
        return row['ids']

    call(encode(tok, 'Answer with YES'), 'warmup', None)
    for n in (22, 44, 12):
        prompt = 'Correct the numbered Python line to handle empty input. Return NUMBER|statement only.\n'
        prompt += ''.join(f'{i}|# Inspect input record {i}\n' for i in range(n))
        msg = [dict(role='user', content=prompt + f'{n}|return rows[0]')]
        ids = encode(tok, msg)
        follow = encode(tok, msg + [
            dict(role='assistant', content=f'{n}|return rows[0]'),
            dict(role='user', content='That is unchanged. Return None for empty input.')])
        call(ids, 'initial')
        retry = call(follow, 'retry')
        repeat = call(follow, 'repeat')
        assert retry == repeat
        if n == 22:
            fresh = call(follow, 'other', 'different')
            assert fresh == retry
            follow[22] = ids[14]
            call(follow, 'diverge', 'different')
        stream.prefix.clear()


if __name__ == '__main__':
    main()
