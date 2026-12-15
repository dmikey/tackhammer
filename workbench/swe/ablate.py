"""Measure operator-only routing and abstention, without loading 4B."""
import hashlib,json,sys
from pathlib import Path
import trial,solve
from engine import resident
from run import generate
from train_repairs import families,prompt
ORIGINAL=solve.complete

def only_small(small,request,limit):
    if not small:raise ValueError('Abstain on generative repair')
    if adapted:return ORIGINAL(True,request,limit)
    model,tok=resident(True)
    return tok.decode(generate(model,tok,request,'stream',limit)['ids']).strip()

def predict(name):
    solve.complete=only_small
    trial.predict(name)
    path=Path(name+'-freeze.json')
    manifest=json.loads(path.read_text())
    manifest['ablation']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    manifest['adapter']=adapted
    path.write_text(json.dumps(manifest,indent=2))
    trace=Path(name+'-trace.jsonl')
    rows=[json.loads(s) for s in trace.read_text().splitlines()]
    for r in rows:
        if r.get('engine')=='4B' and r.get('invalid')=='ValueError':
            r['engine']='abstain'
            del r['invalid']
    trace.write_text(''.join(json.dumps(r)+'\n' for r in rows))

if __name__=='__main__':
    adapted=sys.argv[2]=='light'
    if sys.argv[1]=='predict':predict(sys.argv[2])
    else:
        info=json.load(open(sys.argv[2]+'-freeze.json'))
        assert info['adapter']==adapted and info['ablation']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        trial.check(sys.argv[2])
