"""Validate development receipts and check paired adapter attribution."""
from pathlib import Path
import hashlib
import json

root = Path(__file__).resolve().parent

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    return json.loads(path.read_text())

def load(folder, adapter):
    path = root / folder
    batch = path / 'batch.json'
    assert sha(batch) == read(path/'seal.json')['batch']
    data = read(batch)
    assert data['adapter'] == sha(adapter/'adapters.safetensors')
    row, = data['rows']
    return data['source'], row

prior = root.parent/'repair-types/dispatch'
original = read(root.parent/'repair-feedback/results.json')['rows']
rows = []
for i in (16,26,31,7):
    tag = ('doc' if i==31 else 'new')+str(i)
    src, row = load(tag, root/'adapter')
    key = row['id']
    assert original[key]['original']['status']=='failed'
    verdict = read(root/tag/(key+'.json'))
    assert verdict['batch']==sha(root/tag/'batch.json')
    before, after = verdict['base'], verdict['receipt']
    assert before['baseline'] and verdict['status']=='verified' and after['resolved']
    assert not after['missing'] and not after['regression'] and after['status']==0
    assert before['p']==after['p'] and after['fail'] and set(after['fail'])=={'passed'}
    assert before['fail']==['failed']*len(after['fail'])
    summary = dict(case=key,verified_batch=verdict['batch'],targets=len(after['fail']),preserved=after['p'],
                   strategy=row['meta']['chosen'],advice=row['meta']['advice'])
    for name,adapter in [('start',prior),('prior',prior),('second',root/'contrast')]:
        other_src,other = load(name+str(i),adapter)
        assert (src,key)==(other_src,other['id'])
        summary[name] = dict(same_patch=row['patch']==other['patch'],proposal=bool(other['patch']),
                             advice=other['meta'].get('advice'))
    rows.append(summary)
scores = {}
for f in ('compare.log','contrast-eval.log'):
    data = [json.loads(line) for line in (root/f).read_text().splitlines()]
    assert len(data)==14
    assert [r['name'] for r in data]==['prior','trained']*7
    assert [r['total'] for r in data[::2]]==[20,30,20,40,40,40,40]
    scores[f] = [[r['correct'] for r in data[k::2]] for k in (0,1)]
assert scores['compare.log'][0]==scores['contrast-eval.log'][0]
result=dict(rows=rows, scores=scores)
print(json.dumps(result,indent=2))
