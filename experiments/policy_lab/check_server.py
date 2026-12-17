"""Fail on any regression, missing case or exact training overlap."""
import json
import os
from pathlib import Path
import engine
from run import generate

dest=Path(os.environ['roles'])/'server-ops'
engine.HOME=Path(os.environ['rt'])
frozen=Path(__file__).with_name('server_regression.ndjson').read_text()
if (dest/'test.jsonl').read_text()!=frozen:
    raise ValueError('Regression inputs changed')
rows=frozen.splitlines()
def prompt(line):
    return json.loads(line)['messages'][0]['content']
questions=set(map(prompt,rows))
if len(questions)!=48 or questions.intersection(map(prompt,(dest/'train.jsonl').read_text().splitlines())):
    raise ValueError('Duplicate, missing or leaked examples')
model,tok=engine.resident(True)
engine.prompt_prefix.prefix.clear()
engine.active_bank.select(dest/'adapter')
ok=0
with (dest/'checks.jsonl').open('w') as out:
    for line in rows:
        q,a=json.loads(line)['messages']
        row=generate(model,tok,q['content'],'stream',7)
        result=engine.decoded(tok.decode(row['ids'])).strip()
        ok+=result==a['content']
        print(json.dumps(dict(q=q['content'],expected=a['content'],actual=result,seconds=row['seconds'])),file=out)
print('server-ops',ok,len(rows),flush=True)
if ok!=len(rows):
    raise SystemExit(1)
