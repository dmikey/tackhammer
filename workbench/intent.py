"""Local follow-up classification. The classifier never authorizes an action."""
from functools import lru_cache
from collections import OrderedDict
from hashlib import blake2b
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

class TurnVectors:
    """Bounded worker-local cache. Only score texts supplied by this request."""
    def __init__(self, capacity=128):
        self.rows = OrderedDict()
        self.capacity = capacity

    def encode(self, model, texts):
        keys = [blake2b(t.encode(), digest_size=16).digest() for t in texts]
        missing = {k:t for k,t in zip(keys,texts) if k not in self.rows}
        if missing:
            values = model.encode(list(missing.values()))
            for key, value in zip(missing, values):
                self.rows[key] = value.astype(model.np.float16)
        for key in keys:
            self.rows.move_to_end(key)
        matrix = model.np.asarray([self.rows[k] for k in keys], dtype=model.np.float32)
        while len(self.rows) > self.capacity:
            self.rows.popitem(last=False)
        return matrix


_turn_vectors = TurnVectors()


def relevant_history(prompt,history):
    """Two recent pairs plus at most two related older turns, session only."""
    from vectors import encoder
    turns=[t for t in history[-32:] if t.get('outcome')!='needs-work']
    recent=turns[-2:]
    if len(turns)<=2: return recent
    model=encoder()
    if model is None: return recent
    np=model.np
    past=turns[:-2]
    texts=[prompt[:700]]+[t['user'][:350]+' '+t['assistant'][:250] for t in past]
    matrix=_turn_vectors.encode(model,texts)
    scores=matrix[1:]@matrix[0]
    bonus=np.asarray([t.get('outcome')=='helpful' for t in past],dtype=np.float32)
    eligible=np.flatnonzero(scores>=0.38)
    # Stable sorting retains the more recent turn on tied scores.
    order=np.argsort((scores+0.08*bonus)[eligible],kind='stable')
    return [past[i] for i in sorted(eligible[order[-2:]])]+recent
