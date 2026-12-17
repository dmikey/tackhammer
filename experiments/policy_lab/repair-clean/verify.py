"""Audit locally graded patches and repeated routing measurements."""
from pathlib import Path
import json
from hashlib import sha256

here=Path(__file__).resolve().parent
winner=here.parent/'repair-types/dispatch'

def read(p):
    return json.loads(p.read_text())

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def load(tag,adapter):
    folder=here/tag
    batch=folder/'batch.json'
    assert read(folder/'seal.json')['batch']==digest(batch)
    data=read(batch)
    assert data['adapter']==digest(adapter/'adapters.safetensors')
    row,=data['rows']
    return row,data['source']

original=read(here.parent/'repair-feedback/results.json')['rows']
checks=[]
for index,tag in [('0','new0'),('2','new2'),('17','domain17')]:
    candidate,src=load(tag,here/'adapter')
    key=candidate['id']
    before,origin=load('start'+index,winner)
    assert origin==src and not before['patch'] and before['id']==key
    assert candidate['patch'] and original[key]['original']['status']=='failed'
    record=read(here/tag/(key+'.json'))
    assert record['batch']==digest(here/tag/'batch.json')
    base,verdict=record['base'],record['receipt']
    assert record['status']=='verified' and base['baseline'] and verdict['resolved']
    assert base['fail']==['failed'] and verdict['fail']==['passed']
    assert verdict['p']==base['p'] and not verdict['regression'] and not verdict['missing']
    case=dict(id=key,receipt=tag,preserved=verdict['p'],batch=record['batch'],
              proposed=candidate['meta']['advice'],chosen=candidate['meta']['chosen'])
    for other,path in [('sameold',winner),('sameblend',here/'blend'),('samecauses',here/'causes'),('sameretain',here/'retain'),('samebalanced',here/'balanced'),('routed',winner)]:
        otherrow,source=load(other+index,path)
        assert source==src and otherrow['id']==key
        case[other]=dict(identical=otherrow['patch']==candidate['patch'],advice=otherrow['meta'].get('advice'))
    routed=read(here/('routed'+index)/'batch.json')
    assert routed['dispatch_adapter']==digest(here/'causes/adapters.safetensors')
    assert routed['router']==digest(here.parents[2]/'workbench/swe/clean_context.py')
    checks.append(case)

scores={}
labels=None
for name in ('prior','new','full','blend','blend-compact','causes','retain','reference','balanced'):
    suites=[json.loads(line) for line in (here/(name+'.log')).read_text().splitlines()]
    assert [s['total'] for s in suites]==[20,30,20,40,40,40,40,20]
    membership=[(s['suite'],[a for a,b in s['predictions']]) for s in suites]
    if labels is None:labels=membership
    assert labels==membership
    for s in suites:
        assert s['total']==len(s['predictions'])
        assert s['correct']==sum(a==b for a,b in s['predictions'])
    counts=[s['correct'] for s in suites]
    scores[name]=dict(counts=counts,prior230=sum(counts[:7]),extra20=counts[-1])
old=read(here.parent/'repair-next/verification.json')['scores']['compare.log'][0]
assert sum(old)==186
print(json.dumps(dict(cases=checks,baseline=old,scores=scores),indent=2))
