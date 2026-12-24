"""Publish aggregate inference metrics to the local SwiftUI process."""
import json
import os
import sys
from pathlib import Path
import time


def counters(reset=False):
    runtime = sys.modules.get('run')
    try:
        if reset:
            runtime.usage[:] = [0, 0]
            return {}
        incoming, outgoing = runtime.usage
        if all(type(n) is int and n >= 0 for n in (incoming, outgoing)):
            return dict(usage_input=incoming, usage_output=outgoing)
    except Exception:
        pass
    return {}


def publish(**values):
    # Metrics are best-effort, including reads from older worker versions.
    try:
        destination = os.environ.get('IMPULSE_STUDIO_TELEMETRY')
        if not destination:
            return
        values.update(counters())
        if values.get('stage') == 'Decoding':
            size = getattr(sys.modules.get('run'), 'prompt_size', None)
            if type(size) is int and size >= 0:
                values['prompt_tokens'] = size
        target = Path(destination)
        temporary = target.with_suffix('.pending')
        temporary.write_text(json.dumps(values, allow_nan=False))
        temporary.replace(target)
    except Exception:
        pass


def decode_monitor(model, mx, render=None):
    started = None
    last = 0

    def report(tokens):
        nonlocal started, last
        now = time.monotonic()
        if started is None:
            started = now
        if now-last < (0.055 if render else 0.18):
            return
        last = now
        elapsed = now-started
        # Rendering can signal a user interruption. Keep it outside the metrics guard.
        partial = render(tokens) if render else None
        if partial:
            # Never display a partial control sequence or an unfinished Unicode scalar.
            partial = partial.rstrip("\ufffd")
            head = partial.lstrip().casefold()
            if any(marker.startswith(head) or head.startswith(marker) for marker in
                   ("<think", "<tool_call", "<|", "ask_user", "tool_query", "{")):
                partial = None
        try:
            from runtime_metrics import memory
            publish(stage='Decoding', model=model, tokens=len(tokens),
                    tps=(len(tokens)-1)/elapsed if elapsed>0.05 else None,
                    live=memory(mx,'get_active_memory'), peak=memory(mx,'get_peak_memory'),
                    partial=partial)
        except Exception:
            pass
    return report


def file_stream(name,decode,monitor=None,prefix=''):
    """Private, atomic draft snapshots at most four times per second."""
    import hashlib,tempfile
    destination=os.environ.get('IMPULSE_STUDIO_TELEMETRY')
    if not destination:return monitor
    directory=Path(destination).with_suffix('.drafts')
    key=hashlib.sha256(name.encode()).hexdigest()
    last=None
    files=None
    def emit(tokens):
        nonlocal last,files
        if monitor:monitor(tokens)
        now=time.monotonic()
        if last is not None and now-last<.25:return
        last=now
        try:
            directory.mkdir(mode=0o700,exist_ok=True)
            if directory.is_symlink() or directory.stat().st_uid!=os.getuid():return
            source=prefix+decode(tokens)
            # Index previous drafts as well. A fast file can finish between UI polls.
            if files is None:
                try:
                    previous=json.loads((directory/'current.json').read_text()).get('files',{})
                    files=previous if isinstance(previous,dict) else {}
                except (OSError,ValueError,AttributeError):
                    files={}
            files[name]=key
            snapshot=dict(name=name,key=key,size=len(source),files=files)
            for filename,value in [(key,source),('current.json',json.dumps(snapshot))]:
                with tempfile.NamedTemporaryFile(dir=directory,delete=False,mode='w',encoding='utf8') as out:
                    out.write(value)
                os.replace(out.name,directory/filename)
        except (OSError,UnicodeError):pass
    return emit
