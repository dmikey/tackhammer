"""Export portable, base-pinned conversation weights alongside the original palette blend."""
import sys,json,shutil
from pathlib import Path
from adapter_bundle import digest

def export(rt,old,root):
    proofs={}
    for key,src,base in [('lite',root/'balanced','model-fast'),('conversation',root/'medium','model-q35/0.8B'),
                         ('heavy',root/'heavy','model-q35/4B'),('medium',old/'medium','model-q35/0.8B'),
                         ('palette',old/'palette','model-q35/0.8B')]:
        dest=root/'pack'/key
        dest.mkdir(exist_ok=True,parents=True)
        cfg=json.loads((src/'adapter/adapter_config.json').read_text())
        if Path(cfg['model']).resolve()!=(rt/base).resolve(): raise ValueError(key)
        (dest/'adapter_config.json').write_text(json.dumps({k:cfg[k] for k in ('lora_parameters','num_layers','fine_tune_type')},sort_keys=True))
        shutil.copyfile(src/'adapter/adapters.safetensors',dest/'adapters.safetensors')
        proofs[key]={p:digest(dest/p) for p in ('adapters.safetensors','adapter_config.json')}
        proofs[key]['base']=digest(rt/base/'model.safetensors')
    Path('creative-v1.json').write_text(json.dumps(proofs,indent=2)+'\n')
if __name__=='__main__':export(*map(Path,sys.argv[1:]))
