"""Rebuild the development package from the last two sibling Qwen checkpoints."""
import sys,shutil,hashlib,json
from pathlib import Path
import numpy as np
import mlx.core as mx
from contrast_fit import fit

def build(runtime,evidence,out):
    out.mkdir(exist_ok=False)
    parents=[evidence/p for p in ('incumbent','refreshed')]
    name='adapters.safetensors'
    a,b=[mx.load(str(p/name)) for p in parents]
    if a.keys()!=b.keys() or any(a[k].shape!=b[k].shape for k in a):raise ValueError('LoRA mismatch')
    base=out/'blend'
    base.mkdir()
    for f in ('adapter_config.json','repair_head.npz','observation.json','classifier.json'):
        if (parents[0]/f).read_bytes()!=(parents[1]/f).read_bytes():raise ValueError('Different '+f)
        shutil.copyfile(parents[0]/f,base/f)
    mx.save_safetensors(str(base/name),{k:(v.astype(mx.float32)+.5*(b[k].astype(mx.float32)-v.astype(mx.float32))).astype(v.dtype) for k,v in a.items()})
    corrected=out/'corrected'
    fit(runtime,base,evidence/'dev.jsonl',corrected)
    dst=out/'candidate'
    shutil.copytree(base,dst,ignore=shutil.ignore_patterns('repair_head.npz'))
    h,t=[dict(np.load(p/'repair_head.npz',allow_pickle=False)) for p in (base,corrected)]
    for key in ('weights','prior'):h[key]=h[key]+0.125*(t[key]-h[key])
    np.savez(dst/'repair_head.npz',**h)
    (out/'manifest.json').write_text(json.dumps(dict(parent_sha256=[hashlib.sha256((p/name).read_bytes()).hexdigest() for p in parents],blend=.5,residual=.125),indent=2))

if __name__=='__main__':build(*map(Path,sys.argv[1:]))
