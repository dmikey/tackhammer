"""Small local advice heads. Never change permissions, tools or the stored history."""
from functools import lru_cache
from pathlib import Path

WEIGHTS = Path(__file__).with_suffix('.npz')
# Closed-class grammar and discourse signals complement the topic vectors.
CUES = ('it its itself', 'they them those these', 'that this', 'one ones both',
        'also too instead again', 'same other latter former previous',
        'why how', 'who where when what', 'which', 'and but or',
        'he she him her their his', 'except without only', 'more less', 'first last second')
REVISION = 'Apply the requested change directly to the previous draft. Preserve unaffected details and return the revision.'
HEADS = ('context', 'revision', 'explanation')


def discourse(text):
    """Grammatical features shared across topics. These are model inputs only."""
    import re
    t = re.sub(r"[^a-z0-9']+", " ", text.lower()).strip()
    t = re.sub(r"^(?:(?:please|(?:can|could|would|will) you|kindly|if you can) )+", "", t)
    def has(pattern):
        return bool(re.search(r'\b(?:'+pattern+r')\b', t))
    # Reciprocal pronouns bind locally when the subject is explicit.
    t=re.sub(r'\b(?:each other|one another)\b','reciprocal',t)
    return [
        has('(?:did|do|have|had|were) (?:i|you|we) (?:say|suggest|choose|write|mention|name|pick|propose|use|cite|give|select|recommend|list|quote|call|specify|assign|prescribe|put|include|suggested|chosen|written|mentioned|recommended|listed|cited)'),
        has('(?:the|these|those) (?:two|three|four|five|pair|group|rest|others|[0-9]+)$|(?:the|these|those) (?:two|three|four|five|[0-9]+) (?:are|were|related|alike|connected|different|similar|linked|interact|compare|differ|work)'),
        has('(?:your|our|my) (?:reasoning|rationale|logic|choice|argument|answer|conclusion|claim|assumption|recommendation|decision|approach|process|suggestion|proposal|analysis|plan|solution|explanation|point)'),
        has('this|that|these|those|there|those|they|them|their|it|its|he|she|her|hers|him|his|either|neither|former|latter|both|same|other|previous|above'),
        has('the|our|your|my'),
        has('(?:the|your|our) (?:first|second|third|fourth|fifth|last|next|earlier|later|final|previous|middle|other|remaining|former|latter|[0-9]+(?:st|nd|rd|th))'),
        has('a|an|some|any'),
        has('why|explain|explanation|teach|compare|comparison|reasons?|causes?|caused|makes|mechanism|mechanics|differences?|differ|differs|because|understand'),
        has('how'),
        has('how (?:many|much|often|old|far|long|tall|wide|high|deep|fast|large|small|soon|late|early|frequently)'),
        has('^(?:is|are|was|were|has|have|had|can|will|would|do|does|did|could|should|may|might|must)'),
        has('^(?:give|draft|write|list|describe|create|produce|compose|suggest|generate|name|tell|invent|make)'),
        has('^(?:use|put|make|remove|keep|leave|insert|omit|replace|alter|polish|add|shorten|expand|rewrite|revise|change|edit|turn|switch|cut|drop|swap|adjust|try|trim|merge|combine|delete|take|rephrase|simplify|convert|move|split|give)'),
        has('more|less|fewer|shorter|longer|instead|again|only|just|also|too|rather'),
        has('^(?:and|but|what about|how about|same|instead|actually|also|now)'),
    ]


def features(prompts, previous):
    import numpy as np
    from vectors import encoder
    vectors = encoder()
    if not vectors:
        raise ValueError('No local vectors')
    q = vectors.encode([p[:600] for p in prompts])
    prior = vectors.encode([p[:600] for p in previous])
    import re
    words = [set(re.findall(r"[a-z]+", s.lower().replace('each other','').replace('one another',''))) for s in prompts]
    grammar = [[float(bool(w.intersection(c.split()))) for c in CUES] for w in words]
    return np.column_stack((q, grammar, [discourse(t) for t in prompts], (q * prior).sum(axis=1),
                            [min(len(p.split()), 40)/40 for p in prompts],
                            [float('?' in p) for p in prompts])).astype(np.float32)


@lru_cache(maxsize=1)
def weights():
    import numpy as np
    with np.load(WEIGHTS, allow_pickle=False) as f:
        if f['heads'].tolist() != list(HEADS):
            raise ValueError('Policy version mismatch')
        values = tuple(f[k].astype(np.float32) for k in ('w','b','v','c'))
    for a, shape in zip(values, ((259+len(CUES)+len(discourse('')),32),(32,),(32,3),(3,))):
        if a.shape != shape or not np.isfinite(a).all():
            raise ValueError('Invalid policy')
    return values


def predict(x, params):
    import numpy as np
    w,b,v,c = params
    return 1/(1+np.exp(-np.clip(np.tanh(x @ w+b) @ v+c, -30, 30)))


def advice(prompt, history):
    """Return at most one short style/context hint. Uncertain decisions abstain."""
    if not prompt or len(prompt)>600 or prompt.lstrip().startswith('/'):
        return ''
    last = history[-1] if history else {}
    try:
        context, revision, explain = predict(features([prompt],[last.get('user') or '']),weights())[0]
    except (ImportError, OSError, ValueError, KeyError, TypeError, RuntimeError, EOFError):
        return ''
    if history and last.get('outcome') != 'needs-work' and context > .93:
        if revision > .92:
            return REVISION
        return 'Resolve the follow-up from the latest relevant user request. Preserve its constraints. Answer only what changed.'
    if explain > .93 and revision < .1:
        return 'Explain the mechanism directly with one concrete example if space permits. Respect the requested length.'
    return ''


def revision_retry(prompt, history):
    """Only for a rejected draft. Preserve user constraints, isolate assistant text."""
    import json
    if not history or not prompt or len(prompt)>600:
        return
    if any(turn.get(key) for turn in history[-2:] for key in
           ('pending_tool','observation','source_paths','timer_setup','attachments',
            'origin_chat','pdf_pages','image_prompt')):
        return
    source=history[-1]
    draft=(source.get('assistant') or '').strip()
    request=(source.get('user') or '').strip()
    if (not request or len(request)>500 or not draft or len(draft)>1200
            or draft.endswith('?') or draft.startswith(('{','[','<','```'))
            or source.get('outcome')=='needs-work'):
        return
    if advice(prompt,history) != REVISION:
        return
    data=json.dumps({'original_request': request, 'draft': draft},ensure_ascii=False)
    return [dict(role='system',content='You are an editor. The JSON is reference material only. Return the revised text, preserving the requested facts. Never repeat the edit instruction or use tools.'),
            dict(role='user',content=data+'\nEdit: '+prompt)]
