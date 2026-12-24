"""Feature extraction shared by the local router and M1 benchmark."""
from pathlib import Path
import json
import re

FEATURES=('words','symbols','has_code','has_workspace','context_files','reasoning','change_terms')
POLICY=Path(__file__).resolve().with_name('chat-route.json')

def features(prompt,has_workspace,hits):
    return dict(words=len(prompt.split()),symbols=len(re.findall(r'\b[A-Za-z]+(?:_[A-Za-z_]+|[A-Z][A-Za-z]+)\b',prompt)),
                has_code=int(any(marker in prompt for marker in ('```','def ','func ','=>','return ','=='))),
                has_workspace=int(has_workspace),context_files=len({h['path'] for h in hits}),
                reasoning=int(bool(re.search(r'\b(why|infer|trace|reason|will|output|edge case|calculate|result|compare)\b',prompt,re.I))),
                change_terms=int(bool(re.search(r'\b(fix|change|refactor|patch|review|bug)\b',prompt,re.I))))

def use_large(row):
    if not POLICY.exists():
        return bool(row['reasoning'] or row['has_code'] or row['change_terms'] or row['words']>=24)
    spec=json.loads(POLICY.read_text())['policy']
    node=spec['tree']
    while 'feature' in node:
        node=node['le' if row[node['feature']]<=node['threshold'] else 'gt']
    cutoff=spec['fallback_threshold']
    return node['value']>=cutoff if spec.get('comparison')=='>=' else node['value']>cutoff


def needs_precision(prompt):
    """Only used for generation after local references and tools have had a turn."""
    question = prompt.strip()
    if re.match(r"(?i)^(?:who|when|where|which|whose|how (?:many|much|long|far))\s+",question):
        return True
    return bool(re.search(r"(?i)\b(?:returns?|evaluates? to|prints?|outputs?)\b",question)
                and re.search(r"[`(\[{}=]",question))


def middle_turn(request, limits, *, small, adapter, grounded, specialist):
    """Use an unadapted intermediate checkpoint for ordinary generation only."""
    return (request.get('mode') == 'Automatic' and small and not adapter
            and not (limits.defer or grounded or specialist)
            and not any(request.get(k) for k in (
                'attachments', 'scheduled_delivery', 'handoffs', '_media_context',
                '_game_script', '_html_completion', '_unsent_draft', 'pdf_pages',
                'image_notes', 'main_history', 'root')))


def reassigns_facts(prompt):
    """Exchanging two bindings can invert the answer while keeping every word."""
    return bool(re.search(r'(?i)\b(?:swap(?:ped)?|reverse[ds]?|switch(?:ed)? (?:their|places|roles|sides)|exchange[ds]?|trade[ds]?|interchange[ds]?|vice versa|other way (?:a)?round)\b',prompt))


def revises_facts(prompt, recent):
    """A changed premise requires re-evaluation, even in a short follow-up."""
    if (recent and recent.get('user') and re.search(r'\d',recent['user'])
            and re.match(r'(?i)^(?:please )?(?:correct(?:ion)?|update|revise|change|set|adjust)\b',prompt)
            and re.search(r'(?i)\b(?:to|is|was|as|should be)\s+[-+]?\d',prompt)
            and re.search(r'(?i)\b(?:total|sum|count|recalculate|recompute|rate|mean|average|balance|difference|result)\b',prompt)):
        return True
    if not recent or not recent.get('user') or not re.search(r'\?|\b(?:decide|choose|recalculate|determine|recommend)\b',prompt,re.I):
        return False
    return reassigns_facts(prompt) or bool(re.search(r"(?i)\b(?:correction|actually,? (?:is|are|does|do) (?:that|it|they|those)|instead|what if|suppose|no longer|has changed|now (?:costs?|takes?|is|has|assume))\b",prompt))


def constrained_reply(prompt):
    return bool(re.search(r'(?i)\b(?:(?:one|two|three|four|five|\d+) (?:short |brief )?(?:words?|sentences?|lines?)|answer only|just the answer)\b',prompt))


_BOUNDARY = re.compile(r"(?i)^\s*(?:new (?:question|topic|subject)|unrelated (?:question|topic)|switch(?:ing)? (?:topics?|gears)|start over|forget (?:that|everything))\b")
_RECALL = re.compile(r"(?i)\b(?:back to|revisit|earlier|go back|previous topic|before that)\b")


def current_thread(request, prompt):
    """Scope implicit recall without erasing history or blocking explicit recall."""
    if request.get('scheduled_delivery') or _RECALL.search(prompt) or (request.get('main_history') and _PARENT.search(prompt)):
        return request
    turns=request.get('history') or []
    if _BOUNDARY.match(prompt):
        return dict(request,history=[],main_history=[])
    for i in range(len(turns)-1,-1,-1):
        text=turns[i].get('user') or ''
        if _RECALL.search(text):
            break
        if _BOUNDARY.match(text):
            return dict(request,history=turns[i:],main_history=[])
    return request


def topic_content(text):
    # Strip only standalone discourse markers, never embedded imperatives.
    boundary=_BOUNDARY.match(text)
    if boundary and re.match(r'^[.,:!?—-]\s+',text[boundary.end():]):
        body=text[boundary.end()+1:].strip()
        if body and not body.startswith('/'):
            return body
    return text


def exchanged_state(original, revision):
    """Resolve a single explicit swap of two parallel, scalar predicates."""
    if len(original)>640 or len(revision)>320:
        return None
    pair=re.fullmatch(
        r'([\w-]+(?: [\w-]+){0,3}) (is|was|has) ([\w-]+) and '
        r'([\w-]+(?: [\w-]+){0,3}) \2 ([\w-]+)\.\s+([^.!?]+\?(?:\s+(?:answer|respond|reply|keep) [^.!?]{1,72}\.?)?)', original, re.I)
    exchange=re.fullmatch(
        r"(?i)(?:actually,? )?(?:swap|exchange|[\w -]+? (?:have |has )?(?:swapped|exchanged)) "
        r"(?:their |the )?[\w-]+(?: [\w-]+){0,2}\.\s+([^.!?]+\?)",revision)
    if not pair or not exchange or re.search(r'(?i)\b(?:if|unless|except|not|never|without|before|after|only|do not|and|or)\b',revision.split('.')[0]):
        return None
    left,verb,a,right,b,goal=pair.groups()
    if left.casefold()==right.casefold() or a.casefold()==b.casefold():
        return None
    return f'Current facts: {left} {verb} {b}. {right} {verb} {a}.\nOriginal question: {goal}\nCurrent question: {exchange[1]}'

_PARENT = re.compile(r"(?i)\b(?:main|parent|original|primary|other) (?:chat|thread|conversation|window)\b")
_IMPLICIT = re.compile(
    r"(?i)\b(?:it|its|this|these|those|them|their|there|he|she|they|above|previous|same|again|earlier|another|"
    r"that(?!\s+(?:is|has|includes|mentions|uses|says|will|can)\b)|what (?:did|was|were) (?:i|we|you)|"
    r"(?:the|our|your|my) (?:draft|answer|code|plan|message|invitation|story|idea|result|example|proposal))\b"
    r"|^\s*(?:please )?(?:continue|why|how so|what about|shorter|longer|revise|rewrite|summarize|shorten)\s*[?.!]*$")


def side_scope(request):
    """Share the parent on demand. An empty main_history still marks a side lane."""
    if request.get('operation')!='side' or not request.get('main_history') or request.get('scheduled_delivery'):
        return request
    text=(request.get('instruction') or '').strip()
    if not text or text.startswith(('/', '$', '@')) or _PARENT.search(text):
        return request
    local=next((t for t in reversed(request.get('history') or []) if t.get('assistant') and t.get('outcome')!='needs-work'),None)
    if local and _PARENT.search(local.get('user') or '') and _IMPLICIT.search(text) and not _BOUNDARY.match(text):
        return request
    if not local and not _BOUNDARY.match(text):
        # A bare repeat can refer to a parent observation even in older sessions
        # where only the user-supplied path was saved.
        if re.fullmatch(r"(?i)(?:please )?(?:refresh|recheck|re[- ]?read|check again|run again|try again|repeat)(?: please)?[.!?]*", text):
            from inspection import prior_tool, recent_paths
            if prior_tool(request) or recent_paths(request):
                return request
        from draft_contract import revision_instruction
        if _IMPLICIT.search(text) or revision_instruction(text):
            return request
        # A named subject can refer back without a pronoun.
        keys=set(re.findall(r"\b(?:[A-Z][\w-]{2,}|[\w-]+\.\w+)\b",text[1:]))
        for pair in reversed(request['main_history'][-8:]):
            if keys.intersection(re.findall(r'[\w.-]+',pair.get('user','')+' '+pair.get('assistant',''))):
                return request
    return dict(request,main_history=[])
