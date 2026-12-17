import os,json,turn_policy,sys
from pathlib import Path
root=Path(os.environ['roles'])
rows=list(map(json.loads,(root/'checks.jsonl').read_text().splitlines()))
correct=calls=0
for r in rows:
    def consult():
        global calls
        calls+=1
        return '' if r['actual']=='CHAT' else r['actual']
    v=turn_policy.score(r['q'])
    choice=turn_policy.select(v,'' if r['baseline']=='CHAT' else r['baseline'],consult) or 'CHAT'
    correct+=choice==r['expected']
    if choice!=r['expected']:print(r['q'],choice,r['expected'])
print(correct,len(rows),calls)
