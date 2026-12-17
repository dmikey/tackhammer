"""Store exactly the BF16 values that AdapterBank applies on this quantized base."""
from pathlib import Path
import json
import shutil
import sys


def compact(src, dst, base):
    import mlx.core as mx
    with (base/'model.safetensors').open('rb') as stream:
        header = json.loads(stream.read(int.from_bytes(stream.read(8),'little')))
    weights = mx.load(str(src/'adapters.safetensors'))
    for key in weights:
        if header[key.rsplit('.',1)[0]+'.scales']['dtype'] != 'BF16':
            raise ValueError('Expected BF16 base scales for '+key)
    active = {name:value.astype(mx.bfloat16) for name,value in weights.items()}
    if not all(mx.all(mx.isfinite(w)).item() for w in active.values()):
        raise ValueError('Unrepresentable weight')
    dst.mkdir(exist_ok=False)
    path = dst/'adapters.safetensors'
    mx.save_safetensors(str(path),active)
    restored = mx.load(str(path))
    if restored.keys()!=active.keys() or not all(mx.array_equal(w,restored[k]).item() for k,w in active.items()):
        raise ValueError('Changed active weights')
    shutil.copyfile(src/'adapter_config.json',dst/'adapter_config.json')
    print(len(active),'verified tensors,',path.stat().st_size,'bytes')


if __name__=='__main__':
    compact(*map(Path,sys.argv[1:]))
