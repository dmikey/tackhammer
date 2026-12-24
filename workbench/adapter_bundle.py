"""One adapter inventory for clean and incremental offline builds."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
CORE = 'chat code-v2 intent line repair tools tools-v2 web 4b-web 4b-tools'.split()
SPECIALISTS = {'diagnose': ['c9afcccc0742afeba82673d6332527ba188d4d459ebfeb2298d5313b63d6c416', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983'], 'repair10': ['3b643a2d60b9797422edcf60b05bb20e1c5e66682a1c2b83c1971b1a0c85346e', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983'], 'mail': ['5d57575d73400e754ad2e3bcaf222fff8ba0f2cd677c6ee34bebaab50e309d8c', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983'], 'web-form': ['82ab7359fd1df59b9b808d39a275125fe9b2f179d642acbfcd1a4849fe737c93', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983'], 'roles': ['c015f4272ffc048e6b1c0406f6f4ff35e0521ac44aaade6778d49db51afbf666', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983'], 'role-implementation': ['76e85f6671c005de3937c021ae8cb427510a032e52787d0916e703bf6a54d782', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983'], 'role-tests': ['6653b65c5fa12c601513849df933957790c2ac7ec171907c95142257f21be8cf', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983'], 'role-review': ['6a6720186d2106a92778b13a13e5ece70d055238f651400498aa306cf9405033', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983'], 'server-ops': ['c610091f0f7f426cf18302f6a673f1f7e3149d7ec606781d2e9289e177a23f05', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983'], 'bot-route': ['b44e47bd359cedb7a10ec643b6ac43dfaf667063741705ed7b10a505f5a499c9', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983'], 'sequence': ['8860e60cb339ddcb7c23322742d06b468ac6ca4cee429ac5bd2eaebbc651df40', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983']}
SPECIALISTS.update({'repair-focus': ['716f3ad36d35bda50f346bd4839d41cd1da549b1fa43d5c74f2404385efbd7dd', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983'], 'repair-strategy': ['b239fc757171c65d71db9188ffa2b874a3da464e1e663e6cf1c65bfa69f2e8e5', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983']})
SPECIALISTS['plan-critic'] = ['cb194aff5fca84d31b55f0cf9e0bed78246f5cf6a4723b7e98e5ec0288bd8fb9', '3c1bc1ea599b50b8b5e96f631ce462f464d41cfa00fa9afe283c92abe3e27d3b']
SPECIALISTS['developer'] = ['80a8dacf0c5c2a330c73fcc871573159e49176d5732437810731a5ec97e74484', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983']
SPECIALISTS['response'] = ['dd8ed5770c64337fd92cbc16324e585de2081c8fdcc8487f19cdc74821f4d616', 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983']
OPTIONAL = (*SPECIALISTS,'polyglot','code','q35-collections','q35-bounds')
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
        if key in SPECIALISTS and [digest(weights),digest(config)]!=SPECIALISTS[key]:
            raise ValueError('Unreviewed weights for '+key)
        if key=='polyglot':
            if digest(weights)!='1036c75d8e41d0282a5909a167c692af4437b2cc35ecd1e9a2bb65c10ec8f624':
                raise ValueError('Unreviewed polyglot weights')
            cfg={k:cfg[k] for k in ('fine_tune_type','num_layers','lora_parameters')}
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
        if key in PILOTS or key=='polyglot':
            (dest/'adapter_config.json').write_text(json.dumps(cfg))
        else:
            shutil.copyfile(src/'adapter_config.json',dest/'adapter_config.json')
        for filename in ('adapters.safetensors','adapter_config.json'):
            if (key in PILOTS or key=='polyglot') and filename=='adapter_config.json':
                continue
            if digest(src/filename)!=digest(dest/filename):
                raise ValueError('Incomplete copy for '+key)
    (runtime/'adapter-inventory.json').write_text(json.dumps(list(items),indent=2))


def configured(runtime):
    source=os.environ.get('TACKHAMMER_PILOT_ADAPTERS')
    bundle(runtime,pilot=Path(source) if source else None)
    pack=ROOT/'.local-library/voice-v2/pack'
    if pack.is_dir():
        from creative_layers import manifest
        for name,proof in manifest().items():
            for file in ('adapter_config.json','adapters.safetensors'):
                src=pack/name/file
                if digest(src)!=proof[file]:
                    raise ValueError('Unreviewed creative weights for '+name)
                dest=runtime/'creative-v1'/name/file
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(src,dest)
        inventory=runtime/'adapter-inventory.json'
        inventory.write_text(json.dumps(json.loads(inventory.read_text())+['creative-v1/'+key for key in manifest()],indent=2))
        shutil.copyfile(ROOT/'workbench/creative-v1.json',runtime/'workbench/creative-v1.json')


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
