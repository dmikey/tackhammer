"""Local follow-up classification. The classifier never authorizes an action."""
from functools import lru_cache
from pathlib import Path
import json
import re

anchors = {
    'social': 'hey there|thanks so much|good evening|okay sure|how are you|nice to meet you|hi again|great job|goodbye|you are welcome|yes please|not now',
    'task': 'please implement this|edit my file|help me debug|make this faster|run the tests|change the code|tell me about yourself|what can you do|start a project|explain your answer|write a function',
    'topic': 'latest software releases|reference manual|tutorial examples|news today|python library|weather forecast|swift documentation|cheap flights|api guide|open source tools|history of astronomy'
}

@lru_cache(maxsize=1)
def prototypes():
    from vectors import encoder
    model=encoder()
    if model:
        return {k:model.encode(v.split('|')) for k,v in anchors.items()}

def features(text):
    from vectors import encoder
    bank=prototypes()
    if not bank:
        return {}
    vec=encoder().encode([text])[0]
    f={k:round(float((v@vec).max()),4) for k,v in bank.items()}
    f['words']=len(text.split())
    f['addressed']=int(bool(re.search(r"\b(you|your|my|our|we|me|i|this|that|it)\b",text,re.I)))
    f['specific']=int(bool(re.search(r"\d|\w[._/]\w|[a-z][A-Z]|\b[A-Z]{2,}\b",text)))
    return f

@lru_cache(maxsize=1)
def policy():
    return json.loads(Path(__file__).with_name('intent-policy.json').read_text())

def likely_topic(text):
    try:
        data=features(text)
        if not data or data['addressed']: return False
        if data['topic']>0.42 and data['topic']>max(data['task'],data['social'])+0.1:
            return True
        if data['specific'] and data['social']<0.27 and data['words']<=8:
            return True
        node=policy()
        while 'feature' in node:
            node=node['left' if data[node['feature']]<=node['threshold'] else 'right']
        return bool(data) and node['probability']>=0.8
    except (OSError,ValueError,KeyError,TypeError,ImportError):
        return False

def relevant_history(prompt,history):
    """Two recent pairs plus at most two related older turns, session only."""
    from vectors import encoder
    turns=[t for t in history[-32:] if t.get('outcome')!='needs-work']
    recent=turns[-2:]
    if len(turns)<=2: return recent
    model=encoder()
    if model is None: return recent
    past=turns[:-2]
    matrix=model.encode([prompt[:700]]+[t['user'][:350]+' '+t['assistant'][:250] for t in past])
    scores=matrix[1:]@matrix[0]
    ranked=[(float(s)+0.08*(past[i].get('outcome')=='helpful'),i) for i,s in enumerate(scores) if s>=0.38]
    return [past[i] for i in sorted(i for _,i in sorted(ranked,reverse=True)[:2])]+recent
