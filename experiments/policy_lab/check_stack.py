"""Stage an isolated offline inventory and prove attach/detach on each actual base."""
from pathlib import Path
import json
import sys
import tempfile
import shutil
from adapter_bundle import bundle, PILOTS
from install_local import copy
import engine


def check(rt,pilot,stage):
    for name in ('model','model-fast','model-q35'):
        shutil.copytree(rt/name,stage/name,copy_function=copy)
    copy(rt/'coding-model.json',stage/'coding-model.json')
    bundle(stage,pilot=pilot)
    engine.HOME=stage
    results=[]
    for small,hybrid,keys in (
        (True,False,['edit','intent','line','repair','chat','web','code','tools']+
                    ['pilot-'+k for k,v in PILOTS.items() if v=='model-fast']),
        (False,False,['tools','web']),
        (True,True,['q35-bounds','q35-collections','pilot-dialogue']),
        (False,True,['pilot-dialogue4'])):
        for key in keys:
            model,_=engine.resident(small,adapter=key,coding=hybrid)
            originals=engine.active_bank.original.copy()
            if not originals or engine.active_adapter!=key:
                raise RuntimeError(key)
            restored,_=engine.resident(small,coding=hybrid)
            layers=dict(restored.named_modules())
            if model is not restored or engine.active_adapter or any(layers[k] is not v for k,v in originals.items()):
                raise RuntimeError('Failed to restore '+key)
            results.append(dict(base=engine.base_name(small,hybrid),adapter=key,restored=len(originals)))
            del model,restored,originals,layers
    print(json.dumps(results,indent=2))


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(sys.argv[1]),Path(sys.argv[2]),Path(tmp))
