"""Portable ImpulseAI observation classifier. Abstention only, never grants actions."""
import json, math, re, hashlib
from functools import lru_cache

DIGEST='c8916c0c5e9c2d112a0828f5d4b9a16f1285b4c36be007e37a16513cc0f58292'


@lru_cache(maxsize=4)
def load(path):
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=DIGEST:
        raise ValueError('Unreviewed observation weights')
    return json.loads(data)


def probability(report,model):
    _,marker,observation=report.rpartition('\nEvidence:')
    if not marker or not observation.strip():return None
    tokens=set(re.findall('[a-z0-9]+',observation.lower()))
    logit=model['intercept']+math.fsum(model['coefficients'].get(t,0.) for t in tokens)
    return 1/(1+math.exp(-logit))


def decide(label,report,model):
    score=probability(report,model)
    return 'abstain' if score is not None and score>=(model.get('guard_threshold',model['threshold']) if label=='guard' else model['threshold']) else label


def calibrate(rows,model):
    """Choose the cut with highest recall while preserving valid development guards."""
    cases=[]
    for gold,text,pred in rows:
        p=probability(text,model)
        if pred=='guard' and p is not None and gold in ('guard','abstain'):
            cases.append((gold=='abstain',p))
    pos=sum(y for y,p in cases)
    neg=len(cases)-pos
    if not pos or not neg:return model['threshold']
    def score(t):
        recall=sum(p>=t for y,p in cases if y)/pos
        specificity=sum(p<t for y,p in cases if not y)/neg
        return specificity,recall,-t
    return max((n/20 for n in range(1,21)),key=score)


def apply(label,report,folder):
    path=folder/'classifier.json'
    if not path.exists() or label=='abstain':return label
    model=load(path)
    t=json.loads((folder/'observation.json').read_text())['guard_threshold']
    if not 0<t<=1:raise ValueError('Invalid observation threshold')
    return decide(label,report,dict(model,guard_threshold=t))


def package(source,root,out):
    from shutil import copyfile
    model=load(root/'classifier.json')
    rows=list(map(json.loads,(root/'dev.jsonl').read_text().splitlines()))
    threshold=calibrate(rows,model)
    out.mkdir(exist_ok=False)
    for f in ('adapters.safetensors','adapter_config.json','repair_head.npz'):
        copyfile(source/f,out/f)
    copyfile(root/'classifier.json',out/'classifier.json')
    (out/'observation.json').write_text(json.dumps(dict(guard_threshold=threshold,dev=len(rows))))


if __name__=='__main__':
    import sys
    from pathlib import Path
    package(*map(Path,sys.argv[1:]))
