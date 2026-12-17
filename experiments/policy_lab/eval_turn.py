import json,os,turn_policy
from pathlib import Path
rows=list(map(json.loads,(Path(os.environ['roles'])/'checks.jsonl').read_text().splitlines()))
correct=0
for row in rows:
    v=turn_policy.score(row['q'])
    label=''.join(k for k,n in zip('ITR',v) if n>=.5) or 'CHAT'
    correct+=label==row['expected']
    if label!=row['expected']:print(row['q'],label,tuple(round(n,2) for n in v))
print('raw',correct,len(rows))
