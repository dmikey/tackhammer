"""Reproduce grouped holdout inference from the portable tree without fitting."""
import csv,json,math,statistics
from inference.planner import ROOT,expected,NAMES,FEATURES
from hashlib import sha256
assert sha256((ROOT.parent/'experiments/data/lengths.csv').read_bytes()).hexdigest()=='c7fc8319b64c145b0a42dc57dd8786f946aa0c2a09730cb5c77a9701128d1de9'
schema=json.loads((ROOT/'length-schema.json').read_text())
assert schema['features']==NAMES
groups=schema['split']
ids=[g for partition in groups.values() for g in partition['groups']]
assert sorted(ids)==list(range(24))
for split in ('validation','holdout'):
    rows=[r for r in csv.DictReader(open(ROOT.parent/'experiments/data/lengths.csv')) if int(r['prompt_group']) in groups[split]['groups']]
    assert len(rows)==groups[split]['row_count']
    errors=[]
    for r in rows:
        x=[int(r[f]) for f in FEATURES]
        k=int(r['draft'])
        pred=expected(int(r['small']),x,k)
        errors.append(abs(int(r['accepted'])-pred))
    for name,err in [('candidate',errors),('baseline',[abs(int(r['accepted'])-schema['baseline']['per_draft_mean'][r['draft']]) for r in rows])]:
        metrics={'MAE':statistics.mean(err),'RMSE':math.sqrt(statistics.mean(e*e for e in err))}
        for metric,v in metrics.items():
            assert math.isclose(v,schema['scores'][split][name][metric],abs_tol=1e-10)
        print(split,len(rows),name,metrics)
