"""Small, local advisory heads. Scores never grant a tool call or supply evidence."""
import re
import hashlib
from functools import lru_cache
from pathlib import Path

LABELS=('web','tool','write','chat')
FILE=Path(__file__).with_suffix('.npz')

def encode(rows):
    from vectors import encoder
    import numpy as np
    e=encoder()
    if e is None:raise ValueError('No encoder')
    normalized=[re.sub(r'https?://\S+','',s[:700]).strip() for s in rows]
    x=e.encode(normalized)
    return np.column_stack((x,np.ones(len(rows),dtype='f')*.35))

def lexical(rows):
    """Signed feature hashing keeps words and adjacent pairs bounded on disk."""
    import numpy as np
    x=np.zeros((len(rows),2048),dtype='f')
    for row,text in zip(x,rows):
        text=re.sub(r'https?://\S+','',text[:700].lower())
        tokens=re.findall(r"[a-z]+|[0-9]+|[^\w\s]",text)
        if not tokens:continue
        for token in ['^'+tokens[0]]+tokens+[' '.join(p) for p in zip(tokens,tokens[1:])]:
            i=int.from_bytes(hashlib.blake2s(token.encode(),digest_size=4).digest(),'little')
            row[i%2048]+=1 if i%4096<2048 else -1
        row/=max(1,np.linalg.norm(row))
    return x

def features(requests,answers=None):
    import numpy as np
    x=encode(requests)
    patterns=(
        r'\b(?:online|current|latest|nearby|today|available|public|internet|web|stock|price|weather|tonight|this week|open now|still|search|near|local time)\b',
        r'\b(?:my|our|inbox|calendar|repo|folder|file|database|workspace|terminal|remind|meeting|desktop|install|schedule|ticket|log|send|run)\b',
        r'\b(?:draft|write|rewrite|compose|wording|rephrase|caption|poem|story|slogan|message|blurb|polish|reword|make this|shorten|tone|friendlier|email)\b',
        r'\b(?:why|how does|explain|ideas|difference|brainstorm|concept|pros|meaning|advice|without searching|what does|define)\b')
    def indicators(rows,patterns):
        return np.asarray([[bool(re.search(p,row,re.I)) for p in patterns] for row in rows],dtype='f')*.75
    action=np.column_stack((x,indicators(requests,patterns),lexical(requests)))
    if answers is None:return action
    y=encode(answers)
    cues=indicators(answers,(
        r"\b(?:I could|I can|I will|I['’]ll|let me|going to|checking|working on|I would|I should|you could|you should|usually|typically|probably|likely|might|maybe|try|generally|I think)\b",
        r'\b(?:sent|saved|scheduled|updated|created|found|ran|added|checked|confirmed|moved|returned|opened)\b',
        r'\d',r'\?',r'https?://',r'[:–—]'))
    def words(v):return set(re.findall(r'\b\w{4,}\b',v.lower()))
    related=[[min(len(a.split()),24)/18,len(words(a)&words(q))/max(1,len(words(q)))] for q,a in zip(requests,answers)]
    return np.column_stack((y,(x*y).sum(1),cues,related))

@lru_cache(maxsize=1)
def load():
    import numpy as np
    with np.load(FILE,allow_pickle=False) as f:
        return f['action'],f['completion']

def assess(prompt,answer=None):
    try:
        action,completion=load()
        x=features([prompt])
        scores=x[0]@action
        winner=int(scores.argmax())
        return LABELS[winner],float(scores[winner]-sorted(scores)[-2]),None if answer is None else float(features([prompt],[answer])[0]@completion)
    except (ValueError,ImportError,KeyError,OSError,RuntimeError,IndexError):
        return '',0,None

def review(prompt,answer):
    # Only inspect tentative text after the normal receipt checks. A
    # classifier must never suppress an actual observation or an approval.
    if not prompt or not answer or len(answer)>220 or '\n' in answer.strip():return False
    if not re.fullmatch(r"(?i)(?:sure[,!] )?(?:i(?:['’]ll| will| am going to)|let me|working on|done|completed)\b[^.!?]*[.!]?",answer.strip()):return False
    label,margin,score=assess(prompt,answer)
    return label in ('tool','web') and margin>.08 and score is not None and score<0

_EXPLICIT=re.compile(
    r'(?i)(?:(?:can|could|would|will) you |please )*'
    r'(?:(?:search|browse|check|look(?: up)?|find)(?: on| using)? (?:the )?(?:web|internet|net|online)'
    r'(?: for| about| to (?:see|find out|check|find))? (.+?)'
    r'|(?:find|search for|look up|check) (.+?) (?:online|on the (?:internet|web)))[?!. ]*')
_REFINEMENT=re.compile(
    r'(?i)(?:(?:and |only |show me |how about |what about |anything |any |filter (?:to|by) |just )*)'
    r'((?:used|new|local|nearby|in stock|available now|pre-owned)(?: ones?| listings?)?'
    r'(?: (?:in|near) [a-z -]{2,35})?|(?:ones? )?(?:under|below|over|up to) [£$€]?[0-9,.]+k?'
    r'|(?:in|near) [a-z -]{2,35})(?: only| instead)?[?!. ]*')
_BLOCK=re.compile(r"(?i)\b(?:mine|project|folders?|files?|private|company|team|documents?|contacts?|local files?|disk|inbox|calendar|slack|linear|notion|mcp|database|intranet|auth|login|account|key|pin|access code|personal|medical|ssn|customer|attachments?|clipboard|conversations?|do not|don’t|don\x27t|no web|instead of|without|never|publish|upload|email|send|message|delete|purchase|buy|execute|run|post|schedule|then)\b|[<>;{}]|\d[ -]?\d[ -]?\d[- ]\d{2,}")
def public_terms(req):
    """Build public searches from the current turn or trusted, last successful query only."""
    from retrieval import PRIVATE
    if req.get('operation','chat') not in ('chat','side') or req.get('mode')=='Literal' or any(req.get(k) for k in (
            'scheduled_delivery','pending_tool','timer_candidate','image_notes','pdf_pages','handoffs',
            'relative','source_paths','attachments','bot_run_id','main_history','origin_chat')):return
    text=req.get('instruction','').strip()
    if len(text)>300 or not text or PRIVATE.search(text) or _BLOCK.search(text):return
    explicit=_EXPLICIT.fullmatch(text)
    if explicit:
        q=explicit[1] or explicit[2]
        q=re.sub(r'(?i)^(?:what|which) (.+?) (?:are|is) available (in|near) ',r'\1 available \2 ',q)
        if q.lower() not in ('it','that','this','them'):return q
        return
    previous=(req.get('history') or [{}])[-1]
    ref=_REFINEMENT.fullmatch(text)
    if ref and isinstance(previous,dict) and previous.get('response_state')=='observed' and not any(
        previous.get(k) for k in ('origin_chat','source_paths','pending_tool','attachments','timer_setup')):
        base=previous.get('public_query')
        if not isinstance(base,str) or not base or len(base)>300 or PRIVATE.search(base) or _BLOCK.search(base):return
        term=re.sub(r'(?i)\bones?\b','',ref[1]).strip()
        if re.fullmatch('(?i)used|new|pre-owned',term):
            base=re.sub(r'^(?:used|new|pre-owned) ','',base,count=1)
            return term.lower()+' '+base
        if re.fullmatch(r'(?i)(in|near) [a-z -]+',term):
            location=r'(?i) (?:in|near) [a-z -]{2,35}?(?= (?:under|below|over|up to) |$)'
            if re.search(location,base):return re.sub(location,' '+term,base,count=1)
        if re.search(r'\d',term):
            base=re.sub(r'(?i) (?:under|below|over|up to) [£$€]?[0-9,.]+k?\b','',base)
        return base+' '+term
    if not re.match(r'(?i)^(?:what|which|where|are there|find|show me|any)\b',text):return
    if not re.search(r'(?i)\b(?:available|in stock|on sale|for sale|listings?|vacancies|open now)\b',text):return
    if not re.search(r'(?i)\b(?:in|near|around|online)\b',text):return
    label,margin,_=assess(text)
    if label=='web' and margin>.15:return text.rstrip('?.!')

# Split a beneficiary from the public part of an assisted search. Never strip
# a possessive from the object itself ("find my messages" is private).
_ASSIST=re.compile(
    r"(?i)(?:(?:why )?(?:you won['’]?t|won['’]?t you|can['’]?t you|can you|could you|would you|please|will you) )*"
    r"(?:help (?:me |us )?(?:to )?)?(?:find|locate|look for|search for) (?:me )?(?:an? |some )?"
    r"([a-z][a-z -]{1,50}?) for (?:my|our) (?:mom|mum|mother|dad|father|parents?|sister|brother|friend|family|partner|spouse|wife|husband|daughter|son|grandparents?)"
    r"(?: (?:in|near) (.+?))?[?!. ]*")
_WHERE=re.compile(r'(?i)(?:(?:in|near) )?([a-z][a-z .-]{1,35}(?:, ?[a-z]{2})?)(?:[, ]+ *(?:under|up to|below|max|budget of)? *([$£€][0-9][0-9,]*(?:\.\d{1,2})?)(?: a month| monthly| per month)?)?[?!. ]*')
ASK='What city or area should I look in, and is there a budget or any must-haves? I can search public listings without including personal details.'

def assisted(req):
    from retrieval import PRIVATE
    if req.get('operation') not in ('chat','side') or req.get('mode')=='Literal' or any(req.get(k) for k in (
        'scheduled_delivery','pending_tool','timer_candidate','image_notes','pdf_pages','handoffs','relative',
        'source_paths','attachments','bot_run_id','main_history','origin_chat','root')):return
    text=req.get('instruction','').strip()
    if len(text)>200:return
    direct=_ASSIST.fullmatch(text)
    if direct:
        item,where=direct.groups()
    else:
        last=(req.get('history') or [{}])[-1]
        if not isinstance(last,dict) or last.get('response_state')!='waiting' or last.get('assistant')!=ASK:return
        prev=_ASSIST.fullmatch(last.get('user',''))
        if not prev or prev[2]:return
        item,where=prev[1],text
    if PRIVATE.search(item) or _BLOCK.search(item) or re.search(r'(?i)\b(?:and|or|for|in|near|it|them|records?|documents?|name|contact|photos?|person|saved|history|messages?)\b',item):return
    if not where:return ASK
    place=_WHERE.fullmatch(where)
    if not place or PRIVATE.search(where) or _BLOCK.search(where):return
    city,price=place.groups()
    if re.search(r"(?i)\b(?:under|up|to|below|max|budget|no|not|stop|cancel|actually|yes|thanks|never|forget|wait|later|skip|instead|i|me|you|that|this|don|want|change|don't|please|know|unsure|help)\b",city):return
    if not direct and not price and not re.match(r'(?i)^(?:in|near) ',where) and not re.search(r', *[a-zA-Z]{2}$',city):return
    comparison=' up to ' if re.search(r'(?i)\b(?:up to|max|budget of)\b',where) else ' under '
    return item+' available in '+city.replace(',','')+(comparison+price if price else '')
