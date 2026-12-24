"""Bound visual weights to page decoding. No model or prefix survives a phase change with the wrong adapter."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import logging
from functools import lru_cache
from specialist_policy import page_parts

ROOT = Path(__file__).with_name('composition-v1')


@lru_cache(maxsize=8)
def _digest(path, identity):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def select(runtime, brief, root=ROOT):
    if not brief or runtime.active_adapter is not None or not root.is_dir():
        return ()
    from composition_router import classify
    try:
        base = json.loads((runtime.HOME/'coding-model.json').read_text())['4B']['sha256']['model.safetensors']
    except (OSError, ValueError, KeyError, TypeError):
        return ()
    # Only trusted, packaged adapter directories. User text cannot supply paths.
    candidates=[]
    for folder in [root,*sorted(root.glob('specialist-*'))]:
        if folder.is_symlink() or not folder.is_dir():
            continue
        try:
            meta = json.loads((folder/'adapter_config.json').read_text())
            affinity=classify(brief,meta['classifier']).get(meta.get('label','display'),0)
            row=dict(path=folder,base=meta['base'],targets=meta['targets'],
                     score=affinity,weight=meta['strength'],phase=meta.get('phase','page'))
            if not page_parts('page',[row],base=base):
                continue
            path=folder/'adapters.safetensors'
            st=path.stat()
            identity=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
            if not path.is_symlink() and _digest(path,identity)==meta['sha256']:
                candidates.append(row)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError):
            logging.warning('Skipping incomplete page adapter')
    return page_parts('page',candidates,base=base)


@contextmanager
def activate(runtime, parts, report):
    bank = runtime.active_bank
    if not parts or bank is None or bank.active is not None or runtime.active_adapter is not None:
        yield False
        return
    runtime.prompt_prefix.prefix.clear()
    try:
        try:
            size = bank.compose(parts)
        except (OSError, ValueError, KeyError, RuntimeError, TypeError):
            bank.select(None)
            report('Composition adapter incompatible. Using base model')
            yield False
            return
        report(f'Composing HTML · {size:,} adapter bytes active')
        yield True
    finally:
        bank.select(None)
        runtime.prompt_prefix.prefix.clear()


def looping(ids):
    """Look for a periodic suffix without decoding or scanning the whole page."""
    if len(ids)<96:
        return False
    for width in range(1,33):
        if ids[-width:]!=ids[-2*width:-width]:
            continue
        copies=max(6,96//width)
        if copies*width<=len(ids) and ids[-width:]*copies==ids[-width*copies:]:
            return True
    return False
