"""A single outstanding user interaction over the existing worker pipe."""
import json,sys

def ask(question,options=(),*,source="Tackhammer",free=True):
    packet=dict(question=question[:3000],options=[o[:240] for o in options[:6]],source=source[:160],free=free)
    print(json.dumps(packet),file=sys.__stdout__,flush=True)
    result=json.loads(sys.stdin.readline())
    answer=result.get('reply')
    if not isinstance(answer,str) or (not free and answer not in packet['options']):return None
    return answer[:4096]
