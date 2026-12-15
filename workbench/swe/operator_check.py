"""Synthetic validation only. Does not use benchmark tasks."""
import json,statistics,time
from pathlib import Path
import harness
from engine import resident
from run import generate,mx
for adapter in [None,'repair']:
    m,t=resident(True,adapter=adapter)
    mx.reset_peak_memory()
    cases=[]
    for row in (Path(__file__).resolve().parents[1]/'lora-repair/valid.jsonl').read_text().splitlines():
        q,a=json.loads(row)['messages']
        result=generate(m,t,q['content'],'stream',6)
        cases.append((t.decode(result['ids']).strip()==a['content'],result['seconds']))
    print(adapter,sum(c for c,d in cases),len(cases),statistics.median(d for c,d in cases),mx.get_peak_memory(),flush=True)
