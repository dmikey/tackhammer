"""Compress B-after-A updates via thin QR + SVD. Never form the dense weight delta."""
import json,sys
from pathlib import Path
import numpy as np


def factors(a,b,rank):
    if a.ndim!=2 or b.ndim!=2 or a.shape[1]!=b.shape[0] or not 0<rank<=min(a.shape+b.shape):
        raise ValueError('Invalid LoRA factor shapes or requested rank')
    qa,ra=np.linalg.qr(a.astype(np.float64),mode='reduced')
    qb,rb=np.linalg.qr(b.T.astype(np.float64),mode='reduced')
    u,s,vt=np.linalg.svd(ra@rb.T,full_matrices=False)
    root=np.sqrt(s[:rank])
    return (qa@u[:,:rank])*root, (root[:,None]*vt[:rank])@qb.T, s*s


def compress(src,dst,rank):
    import mlx.core as mx
    cfg=json.loads((src/'adapter_config.json').read_text())
    weights=mx.load(str(src/'adapters.safetensors'))
    saved={}
    energy=kept=0.
    for name in sorted({k.rsplit('.',1)[0] for k in weights}):
        ka,kb=name+'.lora_a',name+'.lora_b'
        a,b,sq=factors(*(np.array(weights[k].astype(mx.float32)) for k in (ka,kb)),rank)
        for key,factor in ((ka,a),(kb,b)):
            if not np.isfinite(factor).all():raise ValueError(key)
            saved[key]=mx.array(factor.astype(np.float32),dtype=weights[key].dtype)
        energy+=sq.sum()
        kept+=sq[:rank].sum()
    assert saved.keys()==weights.keys() and energy>0
    cfg['lora_parameters']['rank']=rank
    dst.mkdir(exist_ok=False)
    mx.save_safetensors(str(dst/'adapters.safetensors'),saved)
    (dst/'adapter_config.json').write_text(json.dumps(cfg))
    print('rank',rank,'retained squared norm',kept/energy,'bytes',(dst/'adapters.safetensors').stat().st_size)

if __name__=='__main__':compress(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]))
