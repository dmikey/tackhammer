"""Read a checkpoint-bound, offline verification panel for Python line repairs."""
from functools import lru_cache
import json
from pathlib import Path
from phase_router import Router

PHASE='python-line-v1'
PANEL=Path(__file__).with_name('verified_recipes.json')


@lru_cache(maxsize=1)
def load_panel():
    from vectors import encoder
    from hybrid_specialists import DOMAINS
    doc=json.loads(PANEL.read_text())
    if doc['phase']!=PHASE or set(doc['weights'])!=set(DOMAINS):
        raise ValueError('Incompatible verification scope')
    catalog={}
    for name,parts in doc['recipes'].items():
        if any(p not in DOMAINS for p,w in parts) or sum(w for p,w in parts)!=1:
            raise ValueError('Invalid specialist composition')
        catalog[PHASE,name]=parts
    router=Router(encoder(),doc['base'],catalog)
    for task,results in doc['train']:
        if set(results)!={'base',*doc['recipes']}:
            raise ValueError('Incomplete training panel')
        for recipe,(passed,tokens) in results.items():
            router.record(PHASE,task,router._key(task),recipe,passed,tokens)
    return router,doc


def selection(home, name, goal, line):
    """Only expand an already eligible expert. Abstention leaves the existing policy intact."""
    from hybrid_specialists import adapter_path
    router,doc=load_panel()
    choice=router.choose_verified(PHASE,goal+'\n'+line)
    if not choice or name not in dict(choice[1]) or len(choice[1])<2:
        return None
    active=json.loads((home/'coding-model.json').read_text())['0.8B']['sha256']['model.safetensors']
    if active!=doc['base']:
        return None
    layers=[]
    for part,weight in choice[1]:
        path,digest=adapter_path(home,part)
        if list(digest)!=doc['weights'][part]:
            return None
        layers.append((path,weight))
    return choice[0],layers
