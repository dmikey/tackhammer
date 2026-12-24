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
    def __init__(self, capacity=2048):
        self.rows = OrderedDict()
        self.capacity = capacity
        self.encoder = None

    def encode(self, model, texts):
        if self.encoder is not model:
            self.rows.clear()
            self.encoder = model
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


def session_focus(prompt,history):
    """A bounded retrieval hint only. Never append prior instructions to a tool request."""
    if not history or len(prompt)>600 or prompt.startswith('/'):return ''
    if not re.search(r'\b(?:it|its|them|those|that|there|earlier|previous|same|again|continue|instead|former|latter|version|above)\b',prompt,re.I):
        return ''
    if re.search(r'\b(?:new topic|unrelated|switch topics|forget that|start over)\b',prompt,re.I):return ''
    # Follow consecutive revisions back to a substantive user request, within
    # this thread only. Skip rejected answers and never reuse live observations.
    chain=[]
    for turn in reversed(history[-5:]):
        user=turn.get('user','').strip()
        if (turn.get('observation') or turn.get('source_paths') or turn.get('timer_setup')
                or turn.get('origin_chat') or turn.get('response_state') in ('cancelled','stopped','denied')
                or user.startswith('/') or turn.get('outcome')=='needs-work'):break
        if not user:continue
        chain.append(user[:210])
        if len(user.split())>=4 and not re.search(r'\b(?:it|them|that|there|again|same|those|instead|previous)\b',user,re.I):
            break
    return ' '.join(dict.fromkeys(chain[-1:]+chain[:1]))[:420]


def relevant_history(prompt,history):
    """Two recent pairs plus at most two related older turns, session only."""
    from vectors import encoder
    turns=[t for t in history[-32:] if t.get('outcome')!='needs-work']
    recent=turns[-2:]
    if len(turns)<=2: return recent
    from retrieval import resource_keys, verified_span
    keys=resource_keys(prompt)
    if keys:
        # Exact references can be resolved without loading the embedding model.
        matched=[t for t in turns[:-2] if verified_span(t,keys)]
        if matched:return matched[-2:]+recent
    model=encoder()
    if model is None: return recent
    np=model.np
    past=turns[:-2]
    def topic(t):
        return t.get('image_prompt','')[:350] or t['user'][:350]
    focus=session_focus(prompt,turns)
    texts=[prompt[:700],focus or topic(recent[-1])]+[topic(t)+' '+t['assistant'][:250] for t in past]
    matrix=_turn_vectors.encode(model,texts)
    scores=matrix[2:]@matrix[0]
    # A weak hit can be rescued by an isolated match to the user-authored
    # subject. Generic chat terms and old assistant guesses provide no votes.
    if len(past)>=3 and float(scores.max())<.38 and not focus:
        def content(text):
            ignore=set('a an the of i to for is you it can how what do did my we are will at in on and please me that this'.split())
            return ' '.join(w for w in re.findall(r'\w+',text.casefold()) if w not in ignore)
        query=content(prompt[:480])
        # Short queries often share a generic verb with an unrelated subject.
        if len(set(query.split()))>=3:
            reduced=_turn_vectors.encode(model,[query]+[content(topic(t)) for t in past])
            semantic=reduced[1:]@reduced[0]
            next_best,best=np.argsort(semantic)[-2:]
            if (scores[best]>=.30 and semantic[best]>=.32 and semantic[best]-semantic[next_best]>=.08
                    and best==scores.argmax()):
                scores[best]=.39
    from retrieval import identifiers
    ids=identifiers(prompt)
    for i,turn in enumerate(past):
        if ids and ids.issubset(identifiers(topic(turn))):
            scores[i]=max(scores[i],.72)
    # For short, weak queries, follow the previous turn's links within this session.
    if focus or (len(prompt.split())<=6 and scores.max()<.38 and not likely_topic(prompt)):
        scores=np.maximum(scores,.72*(matrix[2:]@matrix[1]))
    if ids:
        for i,turn in enumerate(past):
            prior=identifiers(topic(turn))
            if prior and not ids.intersection(prior):scores[i]=-1
    bonus=np.asarray([t.get('outcome')=='helpful' for t in past],dtype=np.float32)
    eligible=np.flatnonzero(scores>=0.38)
    # Stable sorting retains the more recent turn on tied scores.
    order=np.argsort((scores+0.08*bonus)[eligible],kind='stable')
    return [past[i] for i in sorted(eligible[order[-2:]])]+recent
