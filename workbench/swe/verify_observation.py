"""Reconcile sealed patches with VM receipts only when both input and diff match."""
import hashlib
import json
import sys
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def batch(folder):
    path=folder/'batch.json'
    if digest(path)!=read(folder/'seal.json')['batch']:
        raise ValueError(f'Invalid seal for {folder}')
    doc=read(path)
    row,=doc['rows']
    return (doc['source'],row['id'],row['patch']),doc


def verify(root):
    results={}
    for name in ('incumbent','refreshed'):
        suites=list(map(json.loads,(root/(name+'.log')).read_text().splitlines()))
        assert len(suites)==8 and sum(s['total'] for s in suites[:-1])==230
        scores=[]
        for s in suites:
            assert len(s['predictions'])==s['total']
            scores.append(sum(a==b for a,b in s['predictions']))
        results[name]=dict(total=sum(scores[:-1]),boundary=scores[-2],separate=scores[-1])
    receipts={}
    for folder in [*(root/'replay').glob('*'),*root.glob('retry*'),*(root/'final').glob('*')]:
        if not folder.is_dir():continue
        key,doc=batch(folder)
        path=folder/(key[1]+'.json')
        if not path.is_file():continue
        report=read(path)
        if report['batch']!=digest(folder/'batch.json') or report['id']!=key[1]:
            raise ValueError('Wrong receipt')
        before,after=report['base'],report['receipt']
        if report['status']=='verified':
            assert before['baseline'] and before['fail'] and set(before['fail'])=={'failed'}
            assert after['fail']==['passed']*len(before['fail']) and after['status']==0
            assert after['resolved'] and not after['missing'] and not after['regression']
            assert before['p']==after['p']
        receipts[key]=dict(status=report['status'],targets=len(before.get('fail',[])),
                           preserved=after.get('p'),receipt=str(path.relative_to(root)))
    rows={}
    for folder in sorted((root/'final').iterdir()):
        key,doc=batch(folder)
        for field,file in [('adapter','adapters.safetensors'),('repair_head','repair_head.npz'),
                           ('repair_head_classifier','classifier.json'),('repair_head_settings','observation.json')]:
            if doc[field]!=digest(root/'refreshed'/file):raise ValueError('Mismatched '+field)
        rows[key[1]]=receipts.get(key,{'status':'pending' if key[2] else 'no_patch'})
    results['repairs']=rows
    return results


if __name__=='__main__':
    print(json.dumps(verify(Path(sys.argv[1])),indent=2))
