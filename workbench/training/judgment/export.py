"""Export a trained candidate for local runtime staging after evaluation."""
import hashlib
import json
from pathlib import Path
from shutil import copy2

def export(src,root):
    dst=root/'workbench/lora-q35-judgment/adapter'
    cfg=json.loads((src/'adapter_config.json').read_text())
    weights=src/'adapters.safetensors'
    if weights.stat().st_size>4*1024*1024:raise ValueError('Exceeds runtime adapter size')
    with (Path(cfg['model'])/'model.safetensors').open('rb') as f:
        base=hashlib.file_digest(f,'sha256').hexdigest()
    expected=json.loads((root/'coding-model.json').read_text())['0.8B']['sha256']['model.safetensors']
    if base!=expected:raise ValueError('Mismatched base checkpoint')
    metadata={k:cfg[k] for k in ('fine_tune_type','lora_parameters','num_layers')}
    metadata.update(domain='judgment',iterations=cfg['iters'],base_sha256=base,
                    weights_sha256=hashlib.sha256(weights.read_bytes()).hexdigest())
    dst.mkdir(exist_ok=True,parents=True)
    copy2(weights,dst/weights.name)
    (dst/'adapter_config.json').write_text(json.dumps(metadata,indent=2)+'\n')

if __name__=='__main__':
    export(Path('workbench/training/judgment/candidate'),Path.cwd())
