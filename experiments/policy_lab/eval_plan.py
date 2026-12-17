"""Compare unmodified and adapted weights on identical, unseen examples."""
from pathlib import Path
import json,sys,time,collections
root=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(root/'workbench'),str(root)]
from plan_critic import classify, LABEL_BIAS
from inference.adapter_bank import AdapterBank
from mlx_lm import load
d=Path(sys.argv[1])
split=sys.argv[2]
rows=[json.loads(x)['messages'] for x in (d/(split+'.jsonl')).read_text().splitlines()]
model,tok=load(str(Path('model-fast').resolve()))
bank=AdapterBank(model)
prior=LABEL_BIAS.copy()
for name in (n for n in sys.argv[3:] if n!="--calibrated"):
    LABEL_BIAS.update(prior)
    calibrated = '--calibrated' in sys.argv[3:]
    if not calibrated:
        LABEL_BIAS.update(dict.fromkeys(LABEL_BIAS,0.))
    print("active bytes" ,bank.select(None if name=='base' else d/name))
    start=time.monotonic()
    results=[]
    for i in range(0,len(rows),4):
        batch=rows[i:i+4]
        output=classify(model,tok,[q['content'] for q,a in batch])
        results.extend((a['content'],label,p) for (q,a),(label,p) in zip(batch,output))
    counts=collections.Counter((a,b) for a,b,p in results)
    print(name,split,sum(a==b for a,b,p in results),len(results),round(time.monotonic()-start,1),counts,flush=True)
    (d/(name+('-calibrated-' if calibrated else '-')+split+'.json')).write_text(json.dumps(results))
