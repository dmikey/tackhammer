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

previous=root.parent/'repair-guard/combined'
old=read(root.parent/'repair-feedback/results.json')['rows']
result=[]
for offset,folder in [('3','new3'),('14','retry14'),('29','new29')]:
    d=root/folder
    src,row=batch(folder,root/'focused' if offset=='14' else previous)
    key=row['id']
    assert old[key]['original']['status']=='failed'
    records={}
    for name,path in [('start',previous),('control' if offset=='14' else 'new',previous),('paired',root/'combined')]:
        other,x=batch(name+offset,path)
        assert other==src and x['id']==key
        if name=='start': assert not x['patch']
        if name=='paired': assert x['patch']==row['patch'] and x['patch']
        records[name]=dict(advice=x['meta'].get('advice'),identical=x['patch']==row['patch'])
    receipt=read(d/(key+'.json'))
    assert receipt['batch']==digest(d/'batch.json') and receipt['status']=='verified'
    base,after=receipt['base'],receipt['receipt']
    n=len(base['fail'])
    assert base['baseline'] and n and base['fail']==['failed']*n and after['fail']==['passed']*n
    assert after['resolved'] and not after['missing'] and after['regression']==0 and after['p']==base['p']
    result.append(dict(case=key,targets=n,preserved=after['p'],patch=sha256(row['patch'].encode()).hexdigest(),records=records))
scores={}
labels=None
for name,p in [('prior',previous.parent/'live.log'),('candidate',root/'live.log'),('repeat',root/'repeat.log')]:
    suites=list(map(json.loads,p.read_text().splitlines()))
    assert [len(s['predictions']) for s in suites]==[20,30,20,40,40,40,40,20]
    ids=[(s['suite'],a) for s in suites for a,b in s['predictions']]
    if labels is None:labels=ids
    assert ids==labels
    counts=[sum(a==b for a,b in s['predictions']) for s in suites]
    scores[name]=dict(total=sum(counts[:-1]),separate=counts[-1],counts=counts)
m=np.load(root/'combined/repair_head.npz')
x=np.load(root/'dispatch/test.npz')
y=(x['logits']+(x['h']-m['mean'])@m['weights']).argmax(1)
cached=[(str(m['labels'][a]),str(m['labels'][b])) for a,b in zip(x['y'],y)]
def rows(log):
    return [(a,b) for line in (root/log).read_text().splitlines() for a,b in json.loads(line)['predictions']]
live=rows('live.log')
repeat=rows('repeat.log')
assert scores['candidate']==scores['repeat']
assert scores['candidate']['total']>=scores['prior']['total'] and scores['candidate']['counts'][-2]>=39
assert [a for a,b in cached]==[a for a,b in live]
assert [a==b for a,b in cached]==[a==b for a,b in live]
def differences(first,second):
    return [dict(index=i,expected=a,first=b,second=d) for i,((a,b),(c,d)) in enumerate(zip(first,second)) if b!=d]
print(json.dumps(dict(scores=scores,results=result,replay_differences=differences(cached,live),
                      repeat_differences=differences(live,repeat)),indent=2))
