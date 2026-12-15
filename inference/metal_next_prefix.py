"""One-entry, bounded 8-bit prompt-prefix reuse for the MLX stream path.

Retain complete blocks only. Never share the cache between model revisions.
"""

from collections.abc import Sequence

CHUNK = 128
DEFAULT_RETAIN_BYTES = 128 * 1024**2


def reuse_boundary(
    past: Sequence[int], current: Sequence[int], *, chunk: int = CHUNK
) -> int:
    """Reuse complete chunks and leave at least one input token to get fresh logits."""
    if chunk < 1:
        raise ValueError("chunk must be positive")
    limit = min(len(past), max(0, len(current) - 1))
    common = 0
    for i in range(limit):
        if past[i] != current[i]:
            break
        common += 1
    return common // chunk * chunk


class PrefixCache:
    def __init__(self, retain_bytes=DEFAULT_RETAIN_BYTES):
        self.retain_bytes = retain_bytes
        self.key = None
        self.tokens = ()
        self.cache = None
        self.hybrid = None

    def clear(self):
        self.key = None
        self.tokens = ()
        self.cache = None
        self.hybrid = None

    def warm_for(self, model, revision):
        return (self.hybrid is not None and self.hybrid[0]() is model
                and self.hybrid[1] == revision)

    def take(self, key, ids):
        if self.cache is None:
            return None, 0
        boundary = reuse_boundary(self.tokens, ids) if self.key == key else 0
        cache = self.cache
        self.clear()
        if not boundary:
            return None, 0
        # Keep only valid keys. An earlier request may have decoded beyond its prompt.
        for layer in cache:
            if layer.offset < boundary:
                return None, 0
            layer.trim(layer.offset - boundary)
        return cache, boundary

    def retain(self, key, ids, cache):
        self.clear()
        if len(ids) <= CHUNK:
            return
        size = sum(layer.nbytes for layer in cache)
        if size > self.retain_bytes:
            # Packed buffers include generated tokens and spare capacity. Copy
            # only reusable prompt blocks so slices cannot pin a larger buffer.
            if not cache or any(getattr(c, 'storage_bits', None) != 8 for c in cache):
                return
            capacity = cache[0].data[0].shape[2]
            keep = min(len(ids), capacity*self.retain_bytes//size)//CHUNK*CHUNK
            if not keep:
                return
            from inference.collect import mx
            for layer in cache:
                layer.data = tuple(mx.array(x[:, :, :keep, :]) for x in layer.data)
                layer.offset = keep
            mx.eval([layer.data for layer in cache])
            ids = ids[:keep]
        self.key, self.tokens, self.cache = key, tuple(ids), cache


class ReuseStream:
    """Prototype prefill hook preserving the stream path's 128-token block boundaries."""

    def __init__(self, retain_bytes=DEFAULT_RETAIN_BYTES):
        self.prefix = PrefixCache(retain_bytes)

    def prefill(self, model, ids, plan, *, revision):
        # Import here so the cache invariants can be tested on a non-GPU Python runner.
        from inference.calibrate import cache_for, precision
        from inference.collect import mx
        from inference.packed import Packed
        from run import bounded_prefill

        if plan.mode != "stream" or plan.bits != 8:
            raise ValueError("Only compressed stream mode supports this prototype")
        if not 0 < len(ids) <= 4096:
            raise ValueError("Use 1–4096 prompt tokens")
        key = (id(model), revision, plan.fp, plan.bits, plan.step)
        old, reused = self.prefix.take(key, ids)
        precision(model, plan.fp)
        cache = old if old is not None else cache_for(model, 16, plan.step)
        for pos in range(reused, len(ids), CHUNK):
            tokens = mx.array([ids[pos:pos + CHUNK]])
            hidden = bounded_prefill(model, tokens, cache, 3)
            if pos + CHUNK < len(ids):
                mx.eval(hidden)
            if pos == 0:
                cache = [Packed(layer) for layer in cache]
                mx.eval([layer.data for layer in cache])
        first = mx.argmax(model.model.embed_tokens.as_linear(hidden[:, -1:]), axis=-1).item()
        # The caller owns the returned mutable cache for this request.
        return first, cache, reused, key

    def retain(self, key, ids, cache):
        self.prefix.retain(key, ids, cache)
