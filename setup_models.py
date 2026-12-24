"""Fetch the public build snapshot once. Runtime inference stays offline."""
from huggingface_hub import snapshot_download
from workbench.model_bundle import ROOT, MANIFEST, assets, verify
import json

REVISION = '699ffbbc475975e5c7943b7caafb0b5543feb0d4'


def setup(root=ROOT):
    snapshot_download('dmikey/tackhammer', revision=REVISION, local_dir=root, token=False,
                      allow_patterns=['model/*','model-fast/*','model-q35/*','workbench/embedding/*','*/adapter/*'])
    middle = json.loads(MANIFEST.read_text())['2B']
    snapshot_download('mlx-community/Qwen3.5-2B-4bit', revision=middle['revision'],
                      local_dir=root / middle['path'], token=False, allow_patterns=list(middle['sha256']))
    for _, rel, digest in assets():
        verify(root / rel, digest)


if __name__ == '__main__':
    setup()
