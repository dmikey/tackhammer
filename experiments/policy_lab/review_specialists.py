import json,os,engine
from pathlib import Path
from run import generate
engine.HOME=Path(os.environ['rt'])
model,tok=engine.resident(True)
for name,count in [('mail',8),('web-form',16),('diagnose',30),('repair10',20)]:
    path=Path(os.environ['mail' if name in ('mail','web-form') else 'd'])/name
    samples=[json.loads(r)['messages'] for r in (path/'valid.jsonl').read_text().splitlines()[:count]]
    with (path/'evaluation.jsonl').open('w') as f:
        for active in (False,True):
            engine.prompt_prefix.prefix.clear()
            engine.active_bank.select(path/'adapter' if active else None)
            passed=0
            for q,a in samples:
                row=generate(model,tok,q['content'],'stream',80 if name=='mail' else 34)
                answer=engine.decoded(tok.decode(row['ids'])).strip()
                try: ok=json.loads(answer)==json.loads(a['content'])
                except ValueError: ok=answer==a['content']
                print(json.dumps(dict(lora=active,prompt=q['content'],expected=a['content'],answer=answer,ok=ok)),file=f,flush=True)
                passed+=ok
            print(name,active,passed,count,flush=True)
