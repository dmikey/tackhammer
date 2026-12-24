"""Load a reviewed recipe from the runtime, never from the open workspace."""
import json
from pathlib import Path

BASES={'lite':'model-fast','medium':'model-q35/0.8B','heavy':'model-q35/4B','legacy':'model'}
RECIPES={'media':(('media',1.),),'blend':(('media',.75),('voice',.25)),'voice':(('voice',1.),)}
MEDIA={'audio','video','visual','interactive','writing'}
VOICE={'dialogue','humor'}


def resolve(home,small,hybrid,domains,verify):
    key=('medium' if small else 'heavy') if hybrid else ('lite' if small else 'legacy')
    directory=Path(home)/'media-layers'/key
    manifest=directory/'review.json'
    if not manifest.is_file() or not domains:
        return None
    doc=json.loads(manifest.read_text())
    domain=next((d for d in domains if d in MEDIA),domains[0])
    if domain not in MEDIA|VOICE:
        return None
    entry=doc['reviewed'].get(domain)
    if not entry or entry['correct']<=entry['baseline'] or entry['regressions']!=0:
        return None
    kind=entry['recipe']
    if kind not in RECIPES or (kind=='voice')!=(domain in VOICE):
        raise ValueError('Unexpected media recipe')
    def check(path,digest):
        stat=path.stat()
        if path.is_symlink() or not verify(path,digest,(stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)):
            raise ValueError('Mismatched local media weights')
    from model_packs import location
    check(location(home,BASES[key])/'model.safetensors',doc['base_sha256'])
    layers=[]
    for layer,weight in RECIPES[kind]:
        folder=directory/layer
        for name in ('adapters.safetensors','adapter_config.json'):
            check(folder/name,doc[layer][name])
        layers.append((folder,weight))
    return kind,layers
