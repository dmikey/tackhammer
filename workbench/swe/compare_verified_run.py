"""Read-only paired progress, keeping generated and resolved counts distinct."""
import hashlib,json,sys
from pathlib import Path
from collections import Counter
from lite300 import sha,read,load_prediction,outcome

def summarize(folder):
    manifest=read(folder/'manifest.json')
    version=sha(folder/'manifest.json')
    sealed=read(folder/'sealed.json') if (folder/'sealed.json').exists() else None
    members=set(manifest['ids'])
    if len(members)!=len(manifest['ids']) or (sealed is not None and set(sealed)!=members):
        raise ValueError('Inconsistent task membership')
    rows={}
    for key in sorted(members):
        p=folder/'predictions'/(key+'.json')
        g=folder/'grades'/p.name
        if not p.exists() and sealed is None and not g.exists():
            continue
        pred=load_prediction(p,key,version)
        if sealed is not None and sealed[key]!=sha(p):
            raise ValueError('Changed prediction')
        status='ungraded'
        if g.exists():
            grade=read(g)
            if sealed is None or grade['id']!=key or grade['prediction']!=sealed[key]:
                raise ValueError('Unmatched result')
            status=outcome(grade['base'],pred,grade['receipt'])
        rows[key]=(bool(pred.get('patch')),status,'error' in pred)
    return manifest,rows

def compare(previous,current):
    a,old=summarize(previous)
    b,new=summarize(current)
    if a['dataset']!=b['dataset'] or a['archives']!=b['archives'] or set(a['ids'])!=set(b['ids']):
        raise ValueError('Different tasks or checkouts')
    common=old.keys() & new.keys()
    return dict(total=len(b['ids']),predicted=len(new),pending=len(b['ids'])-len(new),
                errors=sum(r[2] for r in new.values()),patches=sum(r[0] for r in new.values()),
                paired=len(common),previously_empty=sum(not old[k][0] for k in common),
                gained_patch=sum(new[k][0] and not old[k][0] for k in common),
                lost_patch=sum(old[k][0] and not new[k][0] for k in common),
                verified_from_empty=sum(not old[k][0] and new[k][1]=='verified' for k in common),
                grades=dict(Counter(r[1] for r in new.values())))
if __name__=='__main__':
    print(json.dumps(compare(*map(Path,sys.argv[1:])),indent=2))
