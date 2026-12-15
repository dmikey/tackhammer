"""Publish aggregate inference metrics to the local SwiftUI process."""
import json
import os
from pathlib import Path
import time


def publish(**values):
    destination = os.environ.get('IMPULSE_STUDIO_TELEMETRY')
    if not destination:
        return
    target = Path(destination)
    temporary = target.with_suffix('.pending')
    try:
        temporary.write_text(json.dumps(values))
        temporary.replace(target)
    except OSError:
        pass


def decode_monitor(model, mx, render=None):
    started = None
    last = 0

    def report(tokens):
        nonlocal started, last
        now = time.monotonic()
        if started is None:
            started = now
        if now-last < 0.18:
            return
        last = now
        elapsed = now-started
        publish(stage='Decoding', model=model, tokens=len(tokens),
                tps=(len(tokens)-1)/elapsed if elapsed>0.05 else None,
                live=mx.get_active_memory(), peak=mx.get_peak_memory(),
                partial=render(tokens) if render else None)
    return report
