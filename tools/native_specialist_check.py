"""Paired, generation-only checks in the native app's isolated conversation runner."""
import json
import os
from pathlib import Path

def compare(request,engine):
    from run import generate
    from specialist_output import decoded
    from specialist_releases import folder
    from specialist_profiles import PROFILES
    cases=json.loads(os.environ['TACKHAMMER_TEST_PROJECT_GOAL'])
    keys=json.loads(os.environ['TACKHAMMER_SPECIALIST_CHECK'])
    prompt=request['instruction']
    if request.get('network_allowed') or len(keys)>4 or len(cases)!=len(keys)*2 or cases.count(prompt)!=1:
        raise ValueError('Invalid offline trial')
    index=cases.index(prompt)
    key=keys[index//2]
    checkpoint,mix=PROFILES[key]
    prior=None
    if index%2:
        prev=request['history'][-1]
        if prev['user']!=cases[index-1]:raise ValueError('Missing prior turn')
        prior=json.loads(prev['assistant'])
    model,tok=engine.resident(checkpoint in ('model-fast','model-q35/0.8B'),coding=checkpoint.startswith('model-q35/'))
    bank=engine.active_bank
    answers={}
    try:
        for arm in ('base','previous','candidate'):
            bank.select(None)
            if arm!='base':
                bank.compose([(folder(engine.HOME,k),v*(.85 if k==key and arm=='candidate' else 1.)) for k,v in mix])
            history=[] if prior is None else [dict(role='user',content=cases[index-1]),dict(role='assistant',content=prior[arm])]
            ids=generate(model,tok,history+[dict(role='user',content=prompt)],'stream',48)['ids']
            answers[arm]=decoded(tok.decode(ids)).strip()
    finally:
        bank.select(None)
    return dict(answer=json.dumps(answers),route='Comparison '+key)
