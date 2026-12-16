"""One adapter inventory for clean and incremental offline builds."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
CORE = 'chat code-v2 intent line repair tools tools-v2 web 4b-web 4b-tools'.split()
OPTIONAL = ('code','q35-collections','q35-bounds')
PILOTS = dict.fromkeys(('coding','bash','docker','devops','sre'),'model-fast')
PILOTS.update(dialogue='model-q35/0.8B',dialogue4='model-q35/4B')


def digest(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def location(key):
    if key=='edit':
        return Path('exact-edit/adapter')
    if key not in (*CORE,*OPTIONAL,*PILOTS):
        raise ValueError('Unknown adapter')
    return Path('workbench')/('lora-'+key)/'adapter'


def bundle(runtime, root=ROOT, pilot=None):
    items={}
    keys=['edit',*CORE,*(k for k in OPTIONAL if (root/location(k)).exists())]
    if pilot:
        keys.extend(PILOTS)
    for key in keys:
        rel=location(key)
        src=pilot/key/'adapter' if key in PILOTS else root/rel
        weights=src/'adapters.safetensors'
        config=src/'adapter_config.json'
        if not weights.stat().st_size:
            raise ValueError('Empty weights for '+key)
        cfg=json.loads(config.read_text())
        if cfg.get('fine_tune_type','lora')!='lora' or not cfg['lora_parameters']['rank']:
            raise ValueError('Invalid adapter '+key)
        if key in PILOTS:
            proof=json.loads((pilot/'pilot.json').read_text())[key]
            if (proof['base']!=PILOTS[key] or digest(weights)!=proof['weights']
                    or digest(config)!=proof['config']):
                raise ValueError('Stale evaluation for '+key)
            # Training arguments include absolute paths. Ship only inference metadata.
            cfg={k:cfg[k] for k in ('fine_tune_type','num_layers','lora_parameters')}
            cfg.update(domain=key,base_sha256=proof['base_sha256'],weights_sha256=proof['weights'])
        items[key]=(src,rel,cfg)
    bases={}
    for key in items:
        if key in PILOTS:
            base=PILOTS[key]
            if base not in bases:
                bases[base]=digest(runtime/base/'model.safetensors')
            if items[key][2]['base_sha256']!=bases[base]:
                raise ValueError('Wrong base for '+key)
    for key,(src,rel,cfg) in items.items():
        dest=runtime/rel
        dest.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src/'adapters.safetensors',dest/'adapters.safetensors')
        if key in PILOTS:
            (dest/'adapter_config.json').write_text(json.dumps(cfg))
        else:
            shutil.copyfile(src/'adapter_config.json',dest/'adapter_config.json')
        for filename in ('adapters.safetensors','adapter_config.json'):
            if key in PILOTS and filename=='adapter_config.json':
                continue
            if digest(src/filename)!=digest(dest/filename):
                raise ValueError('Incomplete copy for '+key)
    (runtime/'adapter-inventory.json').write_text(json.dumps(list(items),indent=2))


def configured(runtime):
    source=os.environ.get('TACKHAMMER_PILOT_ADAPTERS')
    bundle(runtime,pilot=Path(source) if source else None)


if __name__=='__main__':
    configured(Path(sys.argv[1]))


def candidate(home,key,base):
    if PILOTS.get(key)!=base or key not in json.loads((home/'adapter-inventory.json').read_text()):
        raise ValueError('Missing or incompatible pilot')
    path=home/location(key)
    cfg=json.loads((path/'adapter_config.json').read_text())
    if cfg['domain']!=key or digest(path/'adapters.safetensors')!=cfg['weights_sha256']:
        raise ValueError('Invalid adapter identity')
    return path,cfg
