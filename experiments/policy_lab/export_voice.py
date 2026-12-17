"""Package only reviewed inference parameters. Leave training paths out of the runtime."""
import json,sys,shutil
from pathlib import Path
from adapter_bundle import digest

def export(root,runtime):
    manifest={}
    for key in ('medium','heavy','palette'):
        model='4B' if key=='heavy' else '0.8B'
        src=root/key/'adapter'
        dest=root/'pack'/key
        dest.mkdir(parents=True,exist_ok=True)
        cfg=json.loads((src/'adapter_config.json').read_text())
        assert Path(cfg['model']).resolve()==(runtime/'model-q35'/model).resolve()
        (dest/'adapter_config.json').write_text(json.dumps({k:cfg[k] for k in ('lora_parameters','num_layers','fine_tune_type')},sort_keys=True))
        shutil.copyfile(src/'adapters.safetensors',dest/'adapters.safetensors')
        manifest[key]={f:digest(dest/f) for f in ('adapter_config.json','adapters.safetensors')}
        manifest[key]['base']=digest(runtime/'model-q35'/model/'model.safetensors')
    print(json.dumps(manifest,indent=2))
if __name__=='__main__': export(*map(Path,sys.argv[1:]))
