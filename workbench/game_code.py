"""Scope game composition and JavaScript completion LoRAs to a single game decode."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).with_name('game-code-v1')


ART = Path(__file__).with_name('game-art-v1')

@contextmanager
def activate(engine, *, art=False):
    root = ART if art else ROOT
    bank = engine.active_bank
    if (bank is None or engine.active_checkpoint is not False
            or engine.active_adapter is not None or bank.active is not None
            or getattr(bank.model, 'model_type', None) != 'qwen3_5' or not root.is_dir()):
        yield False
        return
    cfg = json.loads((root / 'adapter_config.json').read_text())
    models = json.loads((engine.HOME / 'coding-model.json').read_text())
    if cfg['base'] != models['4B']['sha256']['model.safetensors']:
        yield False
        return
    weights = (root / 'adapters.safetensors').read_bytes()
    if hashlib.sha256(weights).hexdigest() != cfg['sha256']:
        raise ValueError('Invalid game adapter checksum')
    try:
        bank.select(root)
        yield True
    finally:
        bank.select(None)
