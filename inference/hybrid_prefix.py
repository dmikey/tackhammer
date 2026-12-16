"""One bounded Qwen3.5 prefill checkpoint per Impulse stream, never on disk."""
from weakref import ref


def prefill_step(length, large, action):
    # Avoid tiny last chunks and bound transient logits on longer prompts.
    ceiling = 96 if large or action else 128
    if length > 256 and large:
        ceiling = 64
    if length <= ceiling:
        return max(1, length)
    # Leave room for a changed assistant template or a retry suffix.
    span = max(1, length - 16)
    chunks = (span + ceiling - 1) // ceiling
    return max(48, span // chunks)


class HybridPrefill:
    """Only the exact token prefix and the same model/session can resume."""
    def __init__(self, model, ids, stream, revision, action):
        from mlx_lm.models.cache import make_prompt_cache
        self.slot = stream.prefix if stream is not None and revision is not None else None
        # Specialist streams may retain only their invariant system instruction.
        self.fixed = getattr(stream, 'public_tokens', ())
        if self.fixed and tuple(ids[:len(self.fixed)]) != self.fixed:
            self.slot = None
        self.ids = ids
        self.reused = 0
        self.pending = None
        self.model = ref(model)
        self.revision = revision
        self.cache = make_prompt_cache(model)
        if self.slot is not None:
            previous = self.slot.hybrid
            self.slot.clear()
            if previous is not None:
                owner, tag, prefix, layers = previous
                n = len(prefix)
                if (owner() is model and tag == revision and n < len(ids)
                        and tuple(ids[:n]) == prefix):
                    self.cache = layers
                    self.reused = n
                    self.snapshot(n)
        length = len(ids) - self.reused
        self.step = prefill_step(length, len(self.cache) >= 32, action)
        self.boundary = ((length - 16) // self.step) * self.step
        if self.fixed:
            self.boundary = 0
            if not self.reused and len(self.fixed) < length:
                self.step = self.boundary = len(self.fixed)

    def progress(self, done, total):
        if self.slot is None or done <= 0 or done >= total or done > self.boundary:
            return
        if done == self.step:
            # Estimate how many complete KV allocations fit alongside recurrent
            # state. Prefer an earlier boundary over discarding long prompts.
            from mlx_lm.models.cache import KVCache
            attention = [c for c in self.cache if isinstance(c, KVCache)]
            if attention:
                fixed = sum(c.nbytes for c in self.cache if not isinstance(c, KVCache))
                capacity = attention[0].keys.shape[2]
                size = sum(c.nbytes for c in attention)
                block = attention[0].step
                limit = (self.slot.retain_bytes - fixed) * capacity // size // block * block
                self.boundary = min(self.boundary, (limit - self.reused) // self.step * self.step)
        if done == self.boundary:
            self.snapshot(self.reused + done)

    def snapshot(self, end):
        from mlx_lm.models.cache import ArraysCache, KVCache
        from mlx.utils import tree_map
        import mlx.core as mx
        if (end < 96 and not self.fixed) or sum(c.nbytes for c in self.cache) > self.slot.retain_bytes:
            return
        # Make independent array handles before generation mutates the working
        # KV buffers. ArraysCache includes both convolution and recurrent state.
        layers = []
        for layer in self.cache:
            if isinstance(layer, KVCache) and layer.offset == end:
                saved = KVCache()
                saved.state = tree_map(lambda a: mx.array(a) if isinstance(a, mx.array) else a, layer.state)
            elif isinstance(layer, ArraysCache):
                saved = ArraysCache(size=len(layer.cache))
                saved.state = tree_map(lambda a: mx.array(a) if isinstance(a, mx.array) else a, layer.state)
            else:
                return
            layers.append(saved)
        self.pending = (self.model, self.revision, tuple(self.ids[:end]), layers)

    def commit(self):
        if self.slot is not None:
            self.slot.hybrid = self.pending
