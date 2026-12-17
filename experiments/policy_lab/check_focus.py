import json,engine,os
from pathlib import Path
from run import generate
root=Path(os.environ['roles'])
engine.HOME=Path(os.environ['rt'])
model,tok=engine.resident(True)
for key in ['implementation','tests','review']:
    engine.prompt_prefix.prefix.clear()
    engine.active_bank.select(root/key/'adapter')
    ok=0
    with (root/key/'checks.jsonl').open('w') as out:
        for line in (root/key/'valid.jsonl').read_text().splitlines():
            q,a=json.loads(line)['messages']
            row=generate(model,tok,q['content'],'stream',7)
            result=engine.decoded(tok.decode(row['ids'])).strip()
            ok+=result==a['content']
            print(json.dumps(dict(q=q['content'],expected=a['content'],actual=result,seconds=row['seconds'])),file=out)
    print(key,ok,32,flush=True)
