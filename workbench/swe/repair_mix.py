"""Transfer only selected depth ranges between related Qwen LoRA refinements."""
from pathlib import Path
import json,re,shutil,sys,hashlib
import mlx.core as mx

def mix(base, update, out, portion, late):
    file='adapters.safetensors'
    a,b=[mx.load(str(p/file)) for p in (base,update)]
    if set(a)!=set(b) or any(a[k].shape!=b[k].shape for k in a):
        raise ValueError('Mismatched LoRA tensors')
    layer={k:int(re.search(r'layers\.(\d+)\.',k)[1]) for k in a}
    depths=sorted(set(layer.values()))
    cut=depths[len(depths)//2]
    if not 0<=portion<=1:raise ValueError('Invalid portion')
    weights={}
    for k,v in a.items():
        t=portion if (layer[k]>=cut)==late else 0
        weights[k]=(v.astype(mx.float32)+t*(b[k].astype(mx.float32)-v.astype(mx.float32))).astype(v.dtype)
    out.mkdir()
    for name in ('adapter_config.json','repair_head.npz','classifier.json','observation.json'):
        shutil.copyfile(base/name,out/name)
    mx.save_safetensors(str(out/file),weights)
    (out/'mix.json').write_text(json.dumps(dict(portion=portion,late=late,cut=cut,
        parents=[hashlib.sha256((p/file).read_bytes()).hexdigest() for p in (base,update)])))

if __name__=='__main__':
    e,j=map(Path,sys.argv[1:])
    for late,side in enumerate(('early','late')):
        mix(e/'refreshed',j/'rehearsal',j/side,1,bool(late))
        mix(e/'refreshed',e/'incumbent',j/('prior-'+side),0.5,bool(late))
