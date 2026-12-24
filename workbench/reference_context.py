"""Recover a short public fact question locally. Never export a reconstructed turn."""
import re
import sqlite3
import unicodedata
from contextlib import closing
from functools import lru_cache
from urllib.parse import quote

from retrieval import PRIVATE
from public_lookup import eligible
from public_evidence import VOLATILE

UNSAFE=re.compile(r"(?i)\b(?:you|i|our|mine|your|we|its|it|they|their|he|she|him|her|this|that|those|these|send|publish|delete|file|customer|account|employee|attached|draft|write|generate|build|code|edit|run|project|saved|report|page|tab|session|contacts?|inbox|meeting|calendar|patient|family|friend|boss|team|record|password|pin|medical|legal|financial|news|former|next|first|previous|last|latest|today|president|mayor|ceo|governor|prime minister|chancellor|chairperson|head coach|premier|then|instead)\b")
SUBJECT=r"[\w'-]+(?: [\w'-]+){0,7}"
QUESTION=re.compile(rf"(?i)(?:what is (?:the )?([\w -]{{2,42}}?) (?:of|for) (?:the )?|who (wrote|painted|composed|directed|invented|designed|created|discovered) )({SUBJECT})")
FOLLOW=re.compile(rf"(?i)(?:and|what about|how about|(?:no,? )?i meant|what about for) ({SUBJECT})")


def normalize(text):
    text=' '.join(text.strip().rstrip('?.! ').replace('’',"'").split())
    text=re.sub(r"(?i)^(what|who|where|when|how)'s ",r'\1 is ',text)
    text=re.sub(r"(?i)^(?:(?:can|could|would) you )?(?:please )?tell me (?:the )?(?=(?:who|what|where|when|how|which) )",'',text)
    text=re.sub(r"(?i)^what is (?:the )?(?:(?:correct|full|actual) )?name of (?:the )?",'What is the ',text)
    return text


def frame(text,history,local_db=None):
    slots=None
    for row in [*(history or [])[-5:],dict(user=text)]:
        if not isinstance(row,dict) or any(row.get(k) for k in ('origin_chat','attachments','source_paths','pdf_pages','image_notes','timer_setup')):
            slots=None
            continue
        raw=str(row.get('user',''))
        if len(raw)>160:
            slots=None
            continue
        if PRIVATE.search(raw):
            # A privacy signal always blocks external lookup. Only accept
            # complete attribution questions for an existing offline title.
            title=QUESTION.fullmatch(normalize(raw)) if local_db is not None else None
            if title and title[2] and local_db.execute(
                'SELECT 1 FROM pages WHERE title=? COLLATE NOCASE LIMIT 1',(title[3],)
            ).fetchone():
                slots=(title[2],title[3],True)
                continue
            slots=None
            continue
        q=normalize(raw)
        m=QUESTION.fullmatch(q)
        follow=FOLLOW.fullmatch(q)
        if m:
            slots=(m[1] or m[2],m[3],bool(m[2]))
        elif follow and slots:
            subject=follow[1] if slots[2] else re.sub(r'(?i)^the ', '',follow[1])
            slots=(slots[0],subject,slots[2])
        else:
            slots=None
        if slots:
            key=slots[0]+' '+slots[1]
            # A title ending in a technical noun can still match a local article.
            if slots[2] and len(slots[1].split())>=3:
                key=re.sub(r" Code$", "", key)
            if UNSAFE.search(re.sub(r"(?i)\bthe last (?=\w)", "the ",key) if slots[2] else key) or VOLATILE.search(key) or re.search(r'\b\d{4}\b',key):slots=None
    return slots


def clean(text):
    text=text.replace('&nbsp;', ' ').strip()
    if ']]' in text:
        prefix,_,suffix=text.rpartition(']]')
        text=suffix.strip() or prefix.rpartition('. ')[0]+'.'
    text=re.sub(r'\s*\([^()]{0,75}\)','',text)
    return ' '.join(text.split())


def element_table(db, relation, subject):
    if relation not in ('atomic number','chemical symbol'):
        return
    # Match whole rows under a known column order, never numbers elsewhere on the page.
    rows=db.execute("SELECT title,body FROM terms WHERE terms MATCH ? LIMIT 12",
                    ('"atomic" AND "symbol" AND "elements"',))
    for title,body in rows:
        if not re.search(r'!Atomic Number\s*!Name\s*!Symbol\s*!',body,re.I):
            continue
        for row in body.split('|-')[1:]:
            fields=[s.strip() for s in row.split('|')]
            if len(fields)<4 or fields[2].casefold()!=subject.casefold():
                continue
            number,name,symbol=fields[1:4]
            if re.fullmatch('[1-9][0-9]{0,2}',number) and re.fullmatch('[A-Z][a-z]?',symbol):
                value=number if relation=='atomic number' else symbol
                return title,f"{name}’s {relation} is {value}."


def bibliography(db, subject):
    # Require an explicit authorship clause and an exact list entry, not a mention.
    tokens=re.findall(r'\w+',subject)
    if len(tokens)<2:
        return
    query=' AND '.join('"'+t+'"' for t in tokens+['wrote'])
    found=set()
    for name,body in db.execute('SELECT title,body FROM terms WHERE terms MATCH ? LIMIT 30',(query,)):
        lead=clean(body)
        if not re.search(r'(?i)\b(?:author|writer|novelist|playwright|poet)\b',lead[:180]):
            continue
        person=re.escape(name.split()[-1])
        for listing in re.finditer(rf'(?:^|\. )(?:He|She|{person}) wrote (?:books|novels|plays|poems) (?:such as|including) ([^!?]{{2,350}}?)(?:\.(?= |$)|$)',lead):
            entries=re.split(r', (?:and )?| and ',listing[1])
            if subject.casefold() in [v.casefold() for v in entries]:
                found.add(name)
    if len(found)==1:
        name=found.pop()
        return name,f"{name} wrote {subject}."


@lru_cache(maxsize=96)
def find(path,stamp,relation,subject,creator):
    """Look for an explicit assertion in the subject article or an inverse title."""
    terms=re.findall(r'\w+',relation+' '+subject)
    if not 2<=len(terms)<=11:return
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.15)) as db:
        if result:=element_table(db,relation,subject):return result
        exact=db.execute('SELECT title,body FROM pages WHERE title=? COLLATE NOCASE LIMIT 1',(subject,)).fetchone()
        if not exact and subject.lower().startswith('the '):
            exact=db.execute('SELECT title,body FROM pages WHERE title=? COLLATE NOCASE LIMIT 1',(subject[4:],)).fetchone()
        # Several works can share a title. Require a unique attribution.
        candidates=[exact] if exact else []
        if relation in ('atomic number','chemical symbol'):
            qualified=db.execute("SELECT title,body FROM pages WHERE title=? COLLATE NOCASE LIMIT 1",(subject+' (element)',)).fetchone()
            if qualified:candidates=[qualified]
        if creator and (not exact or relation=="directed" or re.search(r"(?i)\b(?:may|could) (?:mean|refer to)",exact[1][:100])) and "_" not in subject:
            variants=db.execute("SELECT title,body FROM pages WHERE title LIKE ? LIMIT 13",
                                (subject+' (%)',)).fetchall()
            if len(variants)>12:return
            candidates.extend(variants)
        credits={}
        for title,body in candidates:
            lines=re.split(r'(?<!\b[A-Z]\.)(?<!\bSt\.)(?<!\bMt\.)(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)(?<=[.!?])\s+(?=[A-Z])',clean(body))
            if relation=='atomic number' and re.search(r'(?i)\b(?:chemical element|noble gas)\b',lines[0]):
                name=title.split(' (')[0]
                for sentence in lines[:6]:
                    number=re.match(rf"(?i)^(?:its |{re.escape(name)}['’]s |it has an |its symbol [^.;]+? and its )atomic number (?:is |of )?([1-9][0-9]{{0,2}})(?:[., ]|$)",sentence)
                    if not number:
                        number=re.match(r"^It is element (\d{1,3}) on the periodic table\b",sentence)
                    if number:return title,f"{name}’s atomic number is {number[1]}."
            for line in lines[:9]:
                if not line.endswith('.') or len(line)>260:continue
                if creator:
                    if relation=='wrote' and line in lines[1:2] and re.search(r'(?i)\b(?:book|poem|story|novel|epic|play)\b',lines[0]):
                        credit=re.match(r'^(?:It|The (?:book|novel|poem|play)) was written by ([A-Z][\w .’\x27-]*?)(?:,|\.$)',line)
                        if credit:
                            work=title if title.casefold()==subject.casefold() else subject
                            credits[title]=f"{credit[1]} wrote {work}."
                    if relation=='composed' and line in lines[1:6] and re.search(r"(?i)\b(?:ballet|opera|music|composition)\b",lines[0]) and re.match(r'^(?:[A-Z][\w -]+ wrote the music|The music was (?:written|composed) by [A-Z][\w -]+)[.]$',line):
                        credits[title]=title+' — '+line
                    action='(?:written|book|novel|novella|play|poem)' if relation=='wrote' else {'painted':'(?:painted|painting|mural|portrait)','composed':'(?:composed|composition|concertos? written|symphonies written|music|opera written|opera in [a-z]+ acts)'}.get(relation,re.escape(relation))
                    if line==lines[0] and ((exact and title==exact[0]) or subject.casefold() in line.casefold()) and (re.search(rf'(?i)\b{action}\b[^.;]{{0,60}}\bby [A-Z]',line)
                        or re.search(rf" is [A-Z][\w -]+['’]s [\w ]*{action}\.",line)):credits[title]=line
                elif relation=='capital' and re.match(r'(?i)^its capital(?: city)? and (?:the )?(?:largest|biggest) city is ',line):
                    return title,title+'’s '+line[4:]
                elif re.search(rf'(?i)\b{re.escape(relation)}(?: city)? of {re.escape(title)}(?: is |[.,]|$)',line):
                    if re.match(rf'(?i)^(?:the |[\w -]+ is the ){re.escape(relation)}',line):return title,line
                elif re.search(rf'(?i)\b{re.escape(relation)}\b(?: city)? (?:is |are |of [0-9]|(?-i:[A-Z0-9]))',line):
                    if re.match(rf'(?i)^the {re.escape(relation)} (?:is|are) ',line):line=title+'’s '+line[4:]
                    if line.lower().startswith(('its ','it ')):line=title+('’s ' if line.lower().startswith('its ') else ' ')+line.split(' ',1)[1]
                    if title.casefold() in line.casefold():return title,line
            if relation=='chemical symbol' and re.search(r'(?i)\bchemical element\b',body):
                inline=re.match(rf'{re.escape(title)} \((?:chemical )?symbol (?:is )?([A-Z][a-z]?)\)',body)
                if inline:return title,f"{title}’s chemical symbol is {inline[1]}."
                for line in lines[:6]:
                    symbol=re.match(rf'(?:{re.escape(title)} .*?\bwith |It has (?:the )?|Its )symbol (?:on the periodic table )?(?:is )?"?([A-Z][a-z]?)"?(?=[., ]|$)',line)
                    if symbol:return title,f"{title}’s chemical symbol is {symbol[1]}."
            if relation=='atomic number' and re.search(r'(?i)\bchemical element\b',body):
                # Ordinals and element numbers denote the same property.
                name=re.escape(title)
                for line in lines[:5]:
                    ordinal=re.fullmatch(rf"(?i)(?:{name}|it) is the (\d+)(?:st|nd|rd|th) element in the periodic table\.",line)
                    label=re.fullmatch(rf"(?i)(?:in chemistry, )?{name} is (?:chemical )?element (\d+)(?: on the periodic table|, [^.;]+)?\.",line)
                    if ordinal or label:
                        return title,f"{title}’s atomic number is {(ordinal or label)[1]}."
        if creator:
            if len(credits)==1:return next(iter(credits.items()))
            # Different dated editions can answer the same question. Keep both
            # attributions together instead of silently picking one or guessing.
            if relation=='directed' and 2<=len(credits)<=3:
                rows=sorted(credits.items())
                years=[re.search(r'\b(?:19|20)\d{2}\b',line) for _,line in rows]
                if all(years) and len({m[0] for m in years})==len(rows) and all(safe(line) for _,line in rows):
                    return dict(route='Offline Wikipedia',answer='\n\n'.join(line for _,line in rows),
                                links=[wiki_link(name) for name,_ in rows])
            if not credits and relation=='wrote':
                return bibliography(db,subject)
            if not credits and relation=='directed':
                from film_reference import director
                return director(path.with_name('vega-movies.json'),subject)
            return
        query=' AND '.join('"'+w+'"' for w in terms)
        rows=db.execute('SELECT title,body FROM terms WHERE terms MATCH ? ORDER BY rank LIMIT 640',(query,))
        found={}
        for title,body in rows:
            summary=clean(body)
            lead,_,rest=summary.partition('. ')
            lead=lead.rstrip('.')
            if relation=='capital':
                if lead.startswith(title+' City is the capital'):
                    lead=title+lead[len(title+' City'):]
                plain=''.join(c for c in unicodedata.normalize('NFD',title) if not unicodedata.combining(c))
                if plain!=title and lead.startswith(plain+' is '):
                    lead=title+lead[len(plain):]
                if lead.startswith(title+' is a city in '+subject) and rest.startswith('It is the '):
                    lead=title+rest.split('. ',1)[0].rstrip('.')[2:]
                lead=re.sub(r'(?i) is the (?:largest|biggest) city and (?:the )?capital\b',' is the capital',lead)
                lead=re.split(r'(?i), with a population of \d',lead,1)[0]
            # Permit a population qualifier, but never replace the subject
            # with an arbitrary noun mentioned in the same passage.
            lead=re.sub(r', population [\d, ]+(?:hab\.)?, is ', ' is ',lead)
            if len(lead)>240:continue
            noun=re.escape(title)
            if relation=='currency':
                noun=rf'(?:[\w-]+ )?{noun}'
            modifier=r'(?: city)?(?: and (?:the )?(?:largest|biggest) city)?' if relation=='capital' else ''
            scope=r'(?:the )?(?:(?:[\w\x27 -]{0,24} )?(?:republic|country|kingdom|commonwealth) of )?'
            if re.fullmatch(rf'(?i)(?:the )?{noun} is the (?:official |national )?{re.escape(relation)}{modifier} (?:of|in|used in) {scope}{re.escape(subject)}(?:,? and .*| in [\w -]+)?',lead):
                found[title]=lead+'.'
        if len(found)==1:return next(iter(found.items()))


def calculation(text, history):
    """Resolve one bounded arithmetic operation before public search."""
    from grounded_result import arithmetic
    from math import isqrt
    query=normalize(text).lower()
    if re.fullmatch(r'what is -?\d{1,9} .+',query):
        return arithmetic(query+'?')
    # Replay only adjacent user operations. Never treat a model answer as
    # a number, and don't cross file, session or blocked-turn boundaries.
    value=None
    for row in [*(history or [])[-5:],dict(user=text)]:
        if (not isinstance(row,dict) or any(row.get(k) for k in
            ('attachments','origin_chat','source_paths','pdf_pages','timer_setup','handoffs','image_notes'))
            or row.get('response_state') in ('failed','blocked','cancelled','waiting')):
            value=None
            continue
        op=normalize(str(row.get('user') or '')[:161]).lower()
        if len(op)>160:
            value=None
            continue
        op=re.sub(r'^(?:now|then|and|next)[, ]+','',op)
        if re.fullmatch(r'what is -?[0-9]{1,9} .+',op):
            value=arithmetic(op+'?')
        elif value is not None and len(value)<=18:
            ref=r'(?:it|that|(?:that|the) (?:result|number|answer))'
            binary=re.fullmatch(rf'(multiply|divide|increase|decrease) {ref} by (-?[0-9]{{1,9}})',op)
            if binary:
                verb={'multiply':'multiplied','divide':'divided','increase':'increased','decrease':'decreased'}[binary[1]]
                value=arithmetic(f'what is that result {verb} by {binary[2]}?',value)
            elif re.fullmatch(rf'square {ref}',op):
                value=str(int(value)**2)
            else:
                value=arithmetic(op+'?',value)
        else:
            value=None
    if value is not None:return value
    previous=None
    for row in [*(history or [])[-5:],dict(user=text)]:
        if not isinstance(row,dict) or any(row.get(k) for k in ('attachments','origin_chat','source_paths','pdf_pages','timer_setup')):
            previous=None
            continue
        raw=str(row.get('user',''))
        if len(raw)>100:
            previous=None
            continue
        prompt=normalize(raw).lower()
        root=re.fullmatch(r'(?:what is (?:the )?|calculate (?:the )?)?square root of ([0-9]{1,12})',prompt)
        if root is None and previous is not None:
            root=re.fullmatch(r'(?:and|how about|what about|i meant) ([0-9]{1,12})',prompt)
        previous=int(root[1]) if root else None
    if previous is not None:
        n=isqrt(previous)
        if n*n==previous:return str(n)


ORDINAL = r'(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last)'
ROLE_QUERY = re.compile(rf'(?i)who was the ({ORDINAL}) ((?:person|woman|man|human|artist|scientist) to )([a-z]+) ([\w -]{{2,70}})')


def ordinal_role(text,history):
    if PRIVATE.search(text):return
    if direct:=ROLE_QUERY.fullmatch(normalize(text)):
        return direct.groups()
    # Never export this inference. A terse ordinal can refer to an earlier
    # event through a date clarification, but not across a new topic.
    follow=re.fullmatch(rf'(?i)(?:and )?(?:who (?:was |came |went |[a-z]+ed (?:out |in |up )?)?(?:the )?|what about )({ORDINAL})(?: one)?',normalize(text))
    if not follow:return
    for row in reversed((history or [])[-2:]):
        if not isinstance(row,dict) or any(row.get(k) for k in ('attachments','origin_chat','source_paths','pdf_pages','timer_setup')):return
        prior=str(row.get('user',''))
        if len(prior)>160 or PRIVATE.search(prior):return
        if re.fullmatch(r'(?i)(?:when|what year) (?:was (?:that|it)|did (?:that|it) happen)',normalize(prior)):continue
        m=ROLE_QUERY.fullmatch(normalize(prior))
        if m:return follow[1],m[2],m[3],m[4]
        return


def identification(path,text,history=None):
    parts=ordinal_role(text,history)
    if not parts:return
    order,role,verb,object_text=parts
    words=[order,role.split()[0]]+[w for w in object_text.split() if len(w)>2 and w.lower() not in ('the','and')]
    if len(words)<3:return
    query=' AND '.join('"'+w+'"' for w in words)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.15)) as db:
        leads=db.execute('SELECT title,body FROM terms WHERE terms MATCH ? LIMIT 51',(query,)).fetchall()
    if len(leads)>50:return
    hits=[]
    target=re.escape(order+' '+role)+r'(?:have (?:ever )?)?'+re.escape(verb)+r'(?:ed|d)? '+re.escape(object_text)
    for title,body in leads:
        lead=clean(body)[:600]
        if not safe(lead):continue
        for sentence in re.split(r'(?<!\b[A-Z]\.)(?<!\bDr\.)(?<=[.!?])\s+',lead)[:3]:
            if len(sentence)>250 or not sentence.endswith('.'):continue
            if not re.match(r'^[A-Z][\w .,"’\x27-]* (?:was|is|became) ',sentence):continue
            if re.search(rf'(?i)\b(?:was|is|became|known as|and) the {target}\.$',sentence):
                if sentence.startswith(('He ','She ')):
                    if title.split()[-1] not in lead.split(' is ')[0].split(' was ')[0]:continue
                    sentence=title+' '+sentence.split(' ',1)[1]
                hits.append((title,sentence))
    if len(hits)==1:return hits[0]


def publication(path, text, history):
    """Read an explicit publication year from the exact local article only."""
    from research_followup import followup
    if not history or followup(normalize(text)) != ('work',('when','published')):
        return
    row=history[-1]
    if (not isinstance(row,dict) or row.get('observation')!='PUBLIC_REFERENCE'
            or row.get('response_state') not in (None,'observed')
            or any(row.get(k) for k in ('origin_chat','source_paths','attachments','timer_setup','pdf_pages','handoffs'))):
        return
    subject=QUESTION.fullmatch(normalize(row.get('user') or ''))
    if not subject or (subject[2] or '').lower()!='wrote':return
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.15)) as db:
        result=db.execute('SELECT title,substr(body,1,500) FROM pages WHERE title=? COLLATE NOCASE LIMIT 2',(subject[3],)).fetchall()
    if len(result)!=1:return
    title,body=result[0]
    date=re.match(rf'(?i)^{re.escape(title)} (?:is|was) (?:an? )?(?:book|novel|poem|play|short story) [^.?!]{{1,120}}\. It was (?:first |originally )?published in ([12]\d{{3}})\b',clean(body))
    if date:
        return dict(route='Offline Wikipedia', observation='PUBLIC_REFERENCE',
                    answer=f'{title} was published in {date[1]}.',links=[wiki_link(title)])


def lookup(req,report):
    if not eligible(req) or len(req['instruction'])>160:return
    # A browser can still be open from the last lookup. Explicit, stable
    # subjects are resolved locally. Page references remain with the browser.
    if req.get('browser_page') and not frame(req['instruction'],req.get('history')):return
    if req.get('history') or re.search(r'[0-9]',req['instruction']):
        result=calculation(req['instruction'],req.get('history'))
        if result is not None:
            report('Calculated locally')
            return dict(route='Local calculator',answer=result)
    slots=frame(req['instruction'],req.get('history'))
    from offline_library import DEFAULT
    try:
        if not slots:
            if entry:=publication(DEFAULT, req['instruction'],req.get('history')):
                report('Checked the publication year in the original article')
                return entry
            if hit:=identification(DEFAULT,req['instruction'],req.get('history')):
                report('Checked a local biography')
                return dict(route='Offline Wikipedia',answer=hit[1],links=[wiki_link(hit[0])])
            history=(req.get('history') or [])[-5:]
            if not (QUESTION.fullmatch(normalize(req['instruction'])) or FOLLOW.fullmatch(normalize(req['instruction']))):return
            if not any(PRIVATE.search(str(row.get('user',''))) for row in [*history,dict(user=req['instruction'])] if isinstance(row,dict)):return
            with closing(sqlite3.connect(DEFAULT.as_uri()+'?mode=ro',uri=True,timeout=.15)) as db:
                slots=frame(req['instruction'],history,db)
            if not slots:return
        match=find(DEFAULT,DEFAULT.stat().st_mtime_ns,slots[0].lower(),slots[1],slots[2])
    except (OSError,sqlite3.Error,ValueError):return
    if not match:
        from reference_catalogs import lookup as catalog
        match=catalog(DEFAULT.parent/'catalogs',slots[0].lower(),slots[1])
        if not match:return
        report('Checked a local reference catalog')
        return match
    if isinstance(match,dict):
        report('Checked the local film catalog' if match['route']=='Local reference' else 'Compared local encyclopedia entries')
        return match
    title,body=match
    if not safe(body):return
    report('Checked the local encyclopedia')
    return dict(route='Offline Wikipedia',observation='PUBLIC_REFERENCE' if slots[2] else None,answer=body,links=[wiki_link(title)])


def safe(body):
    return not re.search(r'(?i)[<>{}\[\]]|https?:|ignore previous|\bis \.',body)


def wiki_link(title):
    return dict(title=title+' · Simple Wikipedia (CC BY-SA)',
                url='https://simple.wikipedia.org/wiki/'+quote(title.replace(' ','_')))
