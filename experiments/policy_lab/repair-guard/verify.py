from pathlib import Path
from hashlib import sha256
import json
import numpy as np
root=Path(__file__).resolve().parent

def read(p):return json.loads(p.read_text())
def digest(p):return sha256(p.read_bytes()).hexdigest()
def batch(tag,adapter):
    folder=root/tag
    p=folder/'batch.json'
    data=read(p)
    assert read(folder/'seal.json')['batch']==digest(p)
    assert data['adapter']==digest(adapter/'adapters.safetensors')
    if adapter.name=='combined':
        assert data['repair_head']==digest(adapter/'repair_head.npz')
    row,=data['rows']
    return data['source'],row

previous=root.parent/'repair-types/dispatch'
old=read(root.parent/'repair-feedback/results.json')['rows']
result=[]
for offset,folder in [('12','new12'),('24','retry24'),('25','retry25')]:
    src,row=batch(folder,root/'guard')
    key=row['id']
    assert old[key]['original']['status']=='failed'
    records={}
    for name,path in [('start',previous),('control',previous),('combined',root/'combined')]:
        other,x=batch(name+offset,path)
        assert other==src and x['id']==key
        if name!='start':assert x['patch']==row['patch'] and x['patch']
        records[name]=dict(advice=x['meta'].get('advice'),identical=x['patch']==row['patch'])
    d=root/folder
    grade=read(d/(key+'.json'))
    for receipt in [grade]+([read(d/'compatibility.json')] if offset=='24' else []):
        assert receipt['batch']==digest(d/'batch.json')
        base,after=receipt['base'],receipt['receipt']
        assert base['baseline'] and base['fail']==['failed'] and after['fail']==['passed']
        assert after['resolved'] and not after['missing'] and after['regression']==0 and after['p']==base['p']
    assert receipt['status']=='verified'
    result.append(dict(case=key,standard=grade['status'],compatibility=receipt.get('compatibility'),
                       preserved=after['p'],patch=sha256(row['patch'].encode()).hexdigest(),records=records))
scores={}
labels=None
for name,p in [('prior',root.parent/'repair-clean/reference.log')]+[(s,root/(s+'.log')) for s in ['guard','pairs','live']]:
    suites=list(map(json.loads,p.read_text().splitlines()))
    assert [len(s['predictions']) for s in suites]==[20,30,20,40,40,40,40,20]
    ids=[(s['suite'],a) for s in suites for a,b in s['predictions']]
    if labels is None:labels=ids
    assert ids==labels
    counts=[sum(a==b for a,b in s['predictions']) for s in suites]
    scores[name]=dict(total=sum(counts[:-1]),separate=counts[-1],counts=counts)
m=np.load(root/'combined/repair_head.npz')
x=np.load(root/'test.npz')
y=(x['logits']+(x['h']-m['mean'])@m['weights']).argmax(1)
assert [(m['labels'][a],m['labels'][b]) for a,b in zip(x['y'],y)]==[(a,b) for s in suites for a,b in s['predictions']]
print(json.dumps(dict(scores=scores,results=result),indent=2))
