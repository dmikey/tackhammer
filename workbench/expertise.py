"""Independent domain inference. No action, capability or permission prediction."""
from functools import lru_cache
from pathlib import Path

import numpy as np


@lru_cache(maxsize=2)
def _weights(path):
    with np.load(path, allow_pickle=False) as model:
        labels, w = model['labels'], model['w']
    if (labels.ndim != 1 or len(labels) < 2 or w.ndim != 2 or
            w.shape[1] != len(labels) or not np.isfinite(w).all()):
        raise ValueError("Invalid domain head")
    return labels, w


def classify(labels, scores, margin=.15):
    if not np.isfinite(scores).all():
        return None
    first, second = scores.argsort()[-2:][::-1]
    return str(labels[first]) if scores[first] - scores[second] >= margin else None


def predict_domain(encoder, brief, confirmed_goal=None, *, model=None, margin=.15):
    """Use history only when the caller has independently resolved a continuation."""
    if encoder is None or not brief.strip():
        return None
    try:
        labels, w = _weights(model or Path(__file__).with_name('expertise.npz'))
        delta = brief.strip()[:800]
        goal = (confirmed_goal or '').strip()[:800]
        texts = [delta] if not goal or goal == delta else [delta, goal]
        scores = encoder.encode(texts) @ w
        current = classify(labels, scores[0], margin)
        if current or len(texts) == 1:
            return current
        return classify(labels, scores.mean(axis=0), margin)
    except (ValueError, OSError, KeyError, IndexError, EOFError):
        return None


