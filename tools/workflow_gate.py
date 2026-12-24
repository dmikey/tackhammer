"""Additional native check after a model-level win. No existing reports are accepted."""
import hashlib,json,os
from pathlib import Path
from unittest.mock import patch

ARMS=('base','previous','candidate')

def verified_win(trials,version,digest):
    if len(trials)<12:return False
    scores=dict.fromkeys(ARMS,0)
    for pair in trials:
        if len(pair)!=2:return False
        for row in pair:
            if row.get('version')!=version or row.get('sha256')!=digest:return False
            for name in ARMS:
                arm=row.get(name,{})
                if not arm.get('used') or arm.get('error') or type(arm.get('passed')) is not bool:return False
                if isinstance(arm.get('value'),dict) and 'fallback' in arm['value']:return False
            if not row['candidate']['passed'] and any(row[k]['passed'] for k in ARMS[:2]):return False
        for name in ARMS:scores[name]+=all(r[name]['passed'] for r in pair)
    return scores['candidate']>max(scores['base'],scores['previous'])

def native_check(args,root,version,ledger,task_id,frozen):
    from run_workflows import main
    from stage_workflows import stage
    key=args.specialist
    pairs=[json.loads(line) for line in args.workflow_tasks.read_text().splitlines()]
    if len(pairs)<12:raise ValueError('Need twelve new workflow pairs')
    used=set()
    for path in args.training:
        for line in path.read_text().splitlines():
            for m in json.loads(line)['messages']:
                if m['role']=='user':
                    used.update(task_id(s) for s in [m['content'],*m['content'].splitlines()])
    for pair in pairs:
        if len(pair)!=2:raise ValueError('Expected paired workflow inputs')
        for task,source,expected in pair:
            if not isinstance(source,str) or not task.strip() or not expected:raise ValueError('Empty test')
            identity=task_id(task)
            if identity in used:raise ValueError('Repeated workflow task')
            used.add(identity)
            (ledger/identity).touch(exist_ok=False)
    # Evaluate the candidate in an isolated diagnostic app. Refuse a stale pack.
    work=root/'native'
    stage(work)
    weights=root/'trial'
    weights.mkdir()
    (weights/'origin').write_text(version)
    (weights/'candidate').symlink_to(frozen.resolve(),target_is_directory=True)
    digest=hashlib.sha256((frozen/'adapters.safetensors').read_bytes()).hexdigest()
    evidence=[]
    with patch.dict(os.environ,TACKHAMMER_TRIAL_WEIGHTS=json.dumps({key:str(weights)})):
        for pair in pairs:
            evidence.append(main(work,[key],{key:pair})[key])
    return verified_win(evidence,version,digest),evidence
