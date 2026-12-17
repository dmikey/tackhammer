"""Export an evaluated planning checkpoint, stripping training paths and optimizer metadata."""
import hashlib
import json
import sys
from pathlib import Path
from shutil import copyfile

def export(source, dest):
    cfg=json.loads((source/'adapter_config.json').read_text())
    cfg={key:cfg[key] for key in ('fine_tune_type','num_layers','lora_parameters')}
    assert cfg['fine_tune_type']=='lora' and cfg['num_layers']==8 and cfg['lora_parameters']['rank'] in (2,4,6,8)
    dest.mkdir(parents=True,exist_ok=True)
    copyfile(source/'adapters.safetensors',dest/'adapters.safetensors')
    (dest/'adapter_config.json').write_text(json.dumps(cfg))
    return [hashlib.sha256((dest/file).read_bytes()).hexdigest() for file in ('adapters.safetensors','adapter_config.json')]

if __name__=='__main__':
    print(json.dumps(export(*map(Path,sys.argv[1:]))))
