"""Pinned Qwen3.5 assets shared by setup, packaging and publication."""
from pathlib import Path
import hashlib
import json
import os
import shutil

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'coding-model.example.json'


def assets():
    spec = json.loads(MANIFEST.read_text())
    source = Path(os.environ.get('TACKHAMMER_Q35_DIR', ROOT / 'model-q35'))
    for size in ('0.8B', '4B'):
        item = spec[size]
        if item['path'] != 'model-q35/' + size:
            raise ValueError('Expected portable model directory')
        for name, digest in item['sha256'].items():
            if Path(name).name != name:
                raise ValueError(name)
            yield source / size / name, Path(item['path']) / name, digest


def verify(path, expected):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Missing regular model file {path}. Run setup_models.py.')
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
            raise ValueError(f'Incorrect SHA-256 for {path}')


def bundle(runtime):
    for src, rel, digest in assets():
        dest = runtime / rel
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
        verify(dest, digest)
    shutil.copyfile(MANIFEST, runtime / 'coding-model.json')


if __name__ == '__main__':
    import sys
    bundle(Path(sys.argv[1]))
