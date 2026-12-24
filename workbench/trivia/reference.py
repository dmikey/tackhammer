"""Local, read-only reference route. Do not infer an action or send chat history online."""
from datetime import date
from functools import lru_cache
from pathlib import Path
import re
from .build import read_cards
from .retrieve import Index,words
from .build import FOCUSED

@lru_cache(maxsize=1)
def cards():
    return read_cards(Path(__file__).with_name('facts.tsv'))

@lru_cache(maxsize=1)
def index():
    try:
        from vectors import encoder
        model=encoder()
    except (ImportError,ValueError,OSError):
        model=None
    return Index(cards(),model)

def unique_subject(q,row):
    # One distinctive subject plus a year can suffice if every matching
    # entry supports exactly the same statement. Exclude unknown qualifiers.
    terms=words(q)-set('did does took home won win winner received named awarded tell me about please give name'.split())
    if not any(t.isdigit() and len(t)==4 for t in terms):return False
    if len(terms)<3 or not any(not t.isdigit() and index().idf.get(t,0)>4 for t in terms):return False
    matches={c['evidence'] for c,keys in zip(cards(),index().keys) if terms<=keys}
    return matches=={row['evidence']}

def choose(q):
    if len(q)>250 or '\n' in q:return
    from project_creation import LANG,ALIASES
    # A task can mention several languages (for example a UI without scripts).
    # The leading language scopes the question. Ignore command line flags.
    language=LANG.search(re.sub(r'(?<!\w)-\w+','',q.lower()))
    langs=set()
    if language and (language[0]!='go' or 'Go' in q or 'in go' in q.lower()):
        langs.add(ALIASES.get(language[0],language[0]))
    year=re.findall(r'\b20\d\d\b',q)
    if not year and not langs and not re.search(r'\b(trivia|quiz|this)\b',q,re.I):return
    from public_evidence import VOLATILE
    if VOLATILE.search(q):return
    if re.search(r'\b(latest|current|today|now|live|upcoming|recent|newest|tomorrow|this year|president is|who is (the )?president)\b',q,re.I):return
    if not (re.search(r'(?i)\bthis (?:date|person|country|place|name|title|artist)\b',q) or re.match(r'(?i)^(?:what|when|where|which|who|how|whose|in|on|name|this|a|an|the|trivia|quiz)\b',q)):return
    if re.search(r'(?i)\b(my|our|your|please (?:run|write)|search|compare|send|browse|open|create|implement|rewrite|edit|fix|draft|download|workspace)\b',q):return
    allowed='api-'+next(iter(langs)) if langs else None
    for row in index().rank(q,n=len(cards()),event=allowed):
        if row['date']>date.today().isoformat():continue
        if (row['category']=='programming')!=bool(allowed):continue
        shared=words(q)&words(row['question']+' '+row['evidence'])
        signal=shared-set(year)-langs-set('how do does did function method name exact use used using can you gets get from by returns return year prize year award which language value into gives there'.split())
        if not signal:return
        if not allowed and len(signal)<(2 if year else 4) and not unique_subject(q,row):return
        if not allowed and not year and not any(len(w)>4 and index().idf[w]>4 for w in signal):return
        return row

def options(row):
    return [row]+[c for c in cards() if c!=row and c['event']==row['event'] and
                  (c['category']=='programming' or c['evidence']==row['evidence'])][:2]

def messages(q,row):
    if len(options(row))>1:
        evidence='\n'.join(f"{i}. {c['question']} — {c['answer']} ({c['evidence']})" for i,c in enumerate(options(row),1))
        return [dict(role='system',content='Choose the numbered reference that answers the exact question, including role and requested type. Return its number only. Return 0 for no match or ambiguity.'),
                dict(role='user',content='References:\n'+evidence+'\nQuestion: '+q)]
    return [dict(role='system',content=FOCUSED),
            dict(role='user',content='Category: '+row['category']+'\n'+q+'\nDated excerpts:\n'+row['date']+' · '+row['evidence'])]

def verify(answer,row):
    if len(options(row))>1:
        return next((c for i,c in enumerate(options(row),1) if str(i)==answer.strip()),None)
    def clean(value):
        return re.sub(r'[,]? and |, ', ', ', value.lower().removeprefix('the ').strip('.'))
    if clean(answer)==clean(row['answer']):return row
    return row if answer.strip(' `\n.').removesuffix('()').casefold()==row['answer'].strip('.').casefold() else None

def direct_match(q,row):
    """Conservative extractive answer when there is no room for inference."""
    if q.casefold().rstrip('?.')==row['question'].casefold().rstrip('?.'):return True
    if re.search(r'(?i)\b(why|explain|difference|instead|except|not|without|second|other|before|after|loser|lost|runner|versus)\b',q):return False
    if unique_subject(q,row):return True
    terms=words(q)
    # Shared nouns alone cannot distinguish opposite operations on the same object.
    # Require all substantive query terms to be accounted for without inference.
    generic=set('how do does did can could should would i you me from by get use using name called give tell please method operator function keyword builtin command syntax api values value their while its keeping award awarded winner winning won took first place'.split())
    evidence=words(row['question']+' '+row['evidence'])
    def stems(tokens):
        return {re.sub(r'(?<=\w{3})s$', '', t) for t in tokens}
    missing=stems(terms-generic)-stems(evidence)
    def anchors(c):
        overlap=terms & words(c['question']+' '+c['evidence'])
        return {w for w in overlap if len(w)>2 and not w.isdigit() and index().idf[w]>3
                and w not in {'how','can','did','does','year','prize','award','name','language','method','function','which','their'}}
    matched=anchors(row)
    if row['category']=='programming':matched.discard(row['event'][4:])
    elif not re.search(r'\b20\d\d\b',q):return False
    if len(matched)<2:return False
    if missing:
        # A single unfamiliar noun may describe the requested entity, but
        # never ignore an unmatched operation or qualifier later in the query.
        noun=re.match(r'(?i)^(?:which|what) (\w+) ',q)
        if not noun or len(matched)<4 or missing!=stems({noun[1].lower()}):return False
    if row['category']!='programming' and re.search(r'(?i)\b(when|where|how many)\b',q):return False
    # Avoid treating a topical match as an answer when competing facts overlap.
    return all(c['evidence']==row['evidence'] or not matched<=anchors(c)
               for c in cards() if c['event']==row['event'])

def supported_by_small_model(q,row,ask):
    # A weak model choosing the first numbered option is insufficient.
    # Require a separate check of the requested operation against the example.
    if row['category']!='programming' or not ask:return False
    system,user=messages(q,row)
    selected=verify(ask(system['content'],user['content'],6),row)
    if selected!=row:return False
    check=ask('Does the reference directly answer the question? If operation, rank, or role differ reply NO. Answer YES or NO only.',
              'Reference: '+row['evidence']+'\nQuestion: '+q,6)
    return check.strip().upper()=='YES'

def respond(req,ask,report,ask_small=None):
    from public_lookup import eligible
    if not eligible(req) or req.get('mode') not in ('Automatic','4B local') or req.get('browser_page'):return
    q=req['instruction'].strip()
    from fact_grounding import resolve_office
    if resolve_office(q.rstrip('?.! '),req.get('history')):return
    from reference_context import normalize
    q=normalize(q)
    follow=re.fullmatch(r'(?i)(?:(?:and|what about|how about|i meant|no,? i meant) (?:in )?|in )?(20\d\d)',q)
    if follow:
        for last in reversed((req.get('history') or [])[-5:]):
            if not isinstance(last,dict) or any(last.get(k) for k in ('origin_chat','attachments','source_paths','image_notes')):break
            previous=normalize(last.get('user') or '')
            if re.fullmatch(r'(?i)(?:(?:and|what about|how about|i meant|no,? i meant) (?:in )?|in )?20\d\d',previous):continue
            if len(re.findall(r'\b20\d\d\b',previous))==1 and choose(previous):
                q=re.sub(r'\b20\d\d\b',follow[1],previous)
            break
    row=choose(q)
    if not row:return
    report('Checking the local reference')
    system,user=messages(q,row)
    answer=ask(system['content'],user['content'],40)
    route='Qwen 3.5 4B · Local reference'
    if answer is None:
        if direct_match(q,row):
            route='Local reference'
        elif supported_by_small_model(q,row,ask_small):
            route='Qwen 3.5 0.8B · Local reference'
        else:return
    else:
        row=verify(answer,row)
    if not row:return
    return dict(route=route,answer=row['evidence'],
                links=[dict(title=row['source'].split('/')[2]+' · '+row['date'],url=row['source'])])
