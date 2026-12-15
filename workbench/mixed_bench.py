"""Measure warm and switching costs on a fixed interleaved holdout slice."""
import json
import statistics
from router_bench import cases
from engine import local_chat, resident

for mode in ('Automatic','4B local'):
    resident(False)
    observations=[]
    for prompt,root,hits,expected in list(cases(1832,24))[:12]:
        response=local_chat(dict(instruction=prompt,mode=mode,root='fixture' if root else '',_fixture_hits=hits))
        observations.append(dict(model=response['route'],seconds=response['seconds'],
                                 correct=response['answer'].strip().strip('`')==expected))
    switches=sum(a['model']!=b['model'] for a,b in zip(observations,observations[1:]))
    print(json.dumps(dict(mode=mode,n=len(observations),exact=sum(r['correct'] for r in observations),
                          seconds=round(sum(r['seconds'] for r in observations),3),
                          median=round(statistics.median(r['seconds'] for r in observations),3),switches=switches)),flush=True)
