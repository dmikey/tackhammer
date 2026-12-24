"""Ground public reference questions before conversational routing."""
import re
import sqlite3
import time
from urllib.parse import quote

from public_lookup import eligible
from retrieval import PRIVATE, evidence_terms

ROLE = r'(?:president|prime minister|governor|mayor|chancellor|ceo|head coach|chairperson|premier)'
BLOCK = re.compile(r"(?i)\b(?:me|i|mine|we|us here|you|your|they|their|he|she|that|this|it|these|those|here|from my|saved|profile|account|file|project|code|workspace|email|contacts?|patient|customer|employee|personal|local|internal|attached|send|write|draft|make|create|run|open|explain how|then|no web|no internet|not|don’t|instead)\b")
LIVE = re.compile(r'(?i)\b(?:'+ROLE+r'|current(?:ly)?|today|incumbent|latest|now|20\d\d)\b')


def reference(subject):
    from offline_library import DEFAULT, senses
    if not DEFAULT.is_file():
        return
    try:
        stamp=DEFAULT.stat().st_mtime_ns
        rows=senses(DEFAULT,stamp,subject)
    except (sqlite3.Error,OSError):
        return
    if len(rows)>1 and ' ' not in subject:
        return
    rows=[row for row in rows if row[0].casefold()==subject.casefold()]
    if len(rows)!=1:
        return
    title,body=rows[0]
    body=body.rsplit(']]',1)[-1].strip().replace(' ()','')
    if len(body)<40 or re.search(r'(?i)may (?:refer to|mean)|[<>{}]',body):
        return
    return title,body,dict(title=title+' · Simple Wikipedia (CC BY-SA)',
                           url='https://simple.wikipedia.org/wiki/'+quote(title.replace(' ','_')))


def excerpt(body):
    sentences=re.split(r'(?<=[.!?])\s+(?=[A-Z])',body)
    return ' '.join(sentences[:3])[:600]


def contextual_role(text,history):
    """Disambiguate only from a named entity in the immediately preceding public turn."""
    if not history or not re.fullmatch(rf"(?i)who (?:is|was) (?:the )?(?:current )?{ROLE}(?: in \d{{4}})?",text):
        return text
    last=history[-1]
    if not isinstance(last,dict) or any(last.get(k) for k in ('origin_chat','source_paths','timer_setup','attachments','outcome')):
        return text
    match=re.fullmatch(r"(?i)who (?:is|was) ([\w '-]{3,65})[?.!]*",str(last.get('user','')).strip())
    if not match:return text
    row=reference(match[1])
    if not row:return text
    role=re.search(ROLE,text,re.I)[0]
    regions=set(re.findall(r'(?i:'+role+r' of (?:the )?)([A-Z][a-z]+(?: [A-Z][a-z]+){0,3})(?=[,. ]|$)',row[1]))
    if len(regions)==1:
        return text+' '+regions.pop()
    return text


US = r"(?:u\.?s\.?(?:a\.?)?|united states(?: of america)?|america)"
OFFICE = rf"(?:vice president|{ROLE})"


def office_question(text):
    """Recover office, jurisdiction and date independently of their order."""
    text=' '.join(text.casefold().replace('’',"'").strip(' ?.!,').split())
    text=re.sub(r"\b(who|what)'s\b",r"\1 is",text)
    text=re.sub(r"\bvp\b","vice president",text)
    text=re.sub(r"\bpotus\b","us president",text)
    years=re.findall(r'\b(?:19|20)\d\d\b',text)
    if len(years)>1:return
    text=re.sub(r'\b(?:(?:in|during|for|as of) )?(?:19|20)\d\d\b,?', ' ',text)
    text=re.sub(r"\b(?:current|currently|today|right now|now)\b"," ",text)
    text=" ".join(text.split())
    text=re.sub(r"^(?:who (?:is|was|serves as|served as)|what (?:is|was) (?:the )?(?:(?:correct|full|actual) )?name of|name) ","",text)
    text=' '.join(text.split()).removeprefix('the ')
    if re.search(r"'s (?:full )?name$",text):
        text=re.sub(r"^what (?:is|was) (?:the )?","",text)
        text=re.sub(r"'s (?:full )?name$","",text)
    match=re.fullmatch(rf"({OFFICE})(?: (?:of|in|for) (?:the )?([\w .'-]+))?",text)
    if match:
        role,scope=match.groups()
    else:
        match=re.fullmatch(rf"({US}|american)(?:'s)? ({OFFICE})",text)
        if not match:return
        scope,role=match.groups()
    if scope and re.search(r'(?i)\b(and|or|then|who|why|how|what|when|before|after|during|next|last|will|would|should|could)\b',scope):return
    if scope and re.fullmatch(US+'|american',scope):scope='United States'
    return role,scope,int(years[0]) if years else None


def blocked_office(q):
    return len(q)>160 or PRIVATE.search(q) or BLOCK.search(re.sub(r"(?i)^(?:no,? )?i meant ","",q))


def resolve_office(text,history):
    """Fold only contiguous public questions. A correction replaces the affected slot."""
    previous=None
    for turn in [*(history or [])[-5:],dict(user=text)]:
        if not isinstance(turn,dict) or any(turn.get(k) for k in ('attachments','source_paths','origin_chat','image_notes')):
            previous=None
            continue
        q=str(turn.get('user','')).strip().rstrip('?.! ')
        if blocked_office(q):
            previous=None
            continue
        parsed=office_question(q)
        if previous:
            role,scope,year=previous
            follow=re.fullmatch(rf"(?i)(?:and (?:in )?|what about |how about |(?:no,? )?i meant )(?:the )?({OFFICE}|vp|{US}|(?:19|20)\d\d)",q)
            if follow:
                value=follow[1].lower()
                if value.isdecimal():year=int(value)
                elif re.fullmatch(US,value):scope='United States'
                else:role='vice president' if value=='vp' else value
                parsed=role,scope,year
            elif parsed and not parsed[1] and role in ('president','vice president') and parsed[0] in ('president','vice president'):
                parsed=parsed[0],scope,parsed[2] or year
        previous=parsed
    return previous


def current_us_presidency(text,year):
    parsed=office_question(text)
    return bool(parsed and parsed[:2]==('president','United States') and parsed[2] in (None,year))


def administration_president(document,role='president'):
    """Accept the unique president heading on the official administration page."""
    from html import unescape
    headings=re.findall(r'<h2\b[^>]*>(.*?)</h2\s*>',document,re.I|re.S)
    names=set()
    for heading in headings:
        heading=unescape(re.sub(r'<[^>]*>',' ',heading))
        match=re.fullmatch(re.escape(role.title())+r' ([A-Z][\w.’-]+(?: [A-Z][\w.’-]+){1,5})',' '.join(heading.split()))
        if match:names.add(match[1])
    return next(iter(names)) if len(names)==1 else None


def administration_lookup(role='president'):
    from urllib.request import Request,ProxyHandler,build_opener
    from web_search import NoRedirect
    url='https://www.whitehouse.gov/administration/'
    opener=build_opener(ProxyHandler({}),NoRedirect())
    try:
        with opener.open(Request(url,headers={'Accept':'text/html','User-Agent':'Tackhammer/1'}),timeout=8) as response:
            if response.headers.get_content_type()!='text/html':return None
            data=response.read(800001)
    except OSError:
        return None
    if len(data)>800000:return None
    name=administration_president(data.decode('utf-8','replace'),role)
    if name:
        return dict(route='Official White House source',
                    answer=name+' is the '+role+' of the United States.',
                    links=[dict(title='The White House administration',url=url)])


def office_response(req,report):
    if not eligible(req) or req.get('browser_page'):return
    text=req['instruction'].strip().rstrip('?.! ')
    if blocked_office(text):return
    parsed=resolve_office(text,req.get('history'))
    if not parsed:return
    role,scope,year=parsed
    if not scope:return
    current=time.localtime().tm_year
    official=scope=='United States' and role in ('president','vice president') and year in (None,current)
    online=req.get('network_allowed') is True and req.get('permissions') in ('Auto','Ask first')
    if official:
        if online and req.get('permissions')=='Auto':
            report('Checking the White House administration page')
            if result:=administration_lookup(role):return result
        if not online or req.get('permissions')=='Auto':
            from trivia.reference import cards
            from datetime import date
            for card in cards():
                if (role=='president' and card['source']=='https://www.whitehouse.gov/administration/'
                    and card['date']==date.today().isoformat() and ' as president ' in card['evidence']):
                    return dict(route='Dated White House reference',answer=card['evidence'],
                                links=[dict(title='White House · '+card['date'],url=card['source'])])
    if not online:
        return dict(route='Tackhammer',answer='I can’t verify that officeholder offline.',_receipt='waiting')
    verb='was' if year and year<current else 'is'
    query=f'Who {verb} {role} of {scope}'+(f' in {year}' if year else '')
    report('Checking the office and date against public sources')
    return dict(route='Tackhammer',web_query=query,provider='Bing',lookup_id='reference',
                answer='Check public sources for “'+query+'”.',_receipt='waiting')


def propose(req,report):
    if result:=office_response(req,report):return result
    from reference_context import lookup as local_reference
    if result:=local_reference(req,report):return result
    if not eligible(req):return
    text=req['instruction'].strip().rstrip('?.! ')
    if not 5<=len(text)<=140 or PRIVATE.search(text) or BLOCK.search(text):return
    kind=re.fullmatch(r"(?i)what (?:kind|type|breed|class|sort) of ([\w -]{2,32}) (?:is|are) (?:an? |the )?([\w '-]{2,65})",text)
    definition=re.fullmatch(r"(?i)(?:who (?:is|was)|what (?:is|are)|define|tell me about) (?:an? |the )?([\w '-]{2,70})",text)
    if not kind and not definition:return
    subject=(kind[2] if kind else definition[1]).strip()
    live=bool(LIVE.search(text))
    if not live:
        from public_evidence import recall
        cached=recall(subject)
        if (cached and not LIVE.search(cached['answer'].partition('\n\n')[2])
                and evidence_terms(subject).union(evidence_terms(kind[1]) if kind else set()) <= evidence_terms(cached['answer'])):
            report('Found a matching saved public source')
            return cached
    row=reference(subject)
    if row and kind and not evidence_terms(kind[1]).intersection(evidence_terms(row[1])):
        row=None
    if row and not live:
        report('Found a matching local encyclopedia entry')
        note=''
        if LIVE.search(excerpt(row[1])):
            from offline_library import DEFAULT
            note='Local encyclopedia snapshot · indexed '+time.strftime('%Y-%m-%d',time.localtime(DEFAULT.stat().st_mtime))+'\n\n'
        return dict(route='Offline Wikipedia',answer=note+excerpt(row[1]),links=[row[2]])
    role=bool(re.match(rf'(?i)^who (?:is|was) (?:the )?(?:current )?{ROLE}\b',text))
    if not (kind or role or re.fullmatch(r"(?i)who (?:is|was) [\w'-]+(?: [\w'-]+){1,4}",text)):
        return
    if req.get('network_allowed') is not True or req.get('permissions') not in ('Ask first','Auto'):
        return dict(route='Tackhammer',answer='I couldn’t verify that locally. Internet access is off.',_receipt='waiting')
    query=contextual_role(text,req.get('history')) if role else subject+(' '+kind[1] if kind else '')
    if role and query==text and re.fullmatch(rf"(?i)who (?:is|was) (?:the )?(?:current )?{ROLE}(?: in (?:\d{{4}}|office))?",text):
        return dict(route='Tackhammer',answer='Which country, region or organization do you mean?',_receipt='waiting')
    report('Checking whether a current public source is available')
    return dict(route='Tackhammer',web_query=query,provider='Bing',lookup_id='reference',
                answer='Check public sources for “'+query+'”.',_receipt='waiting')


def lookup(req):
    if req.get('online_approved') is not True:
        raise ValueError('Approve the public reference search first.')
    from web_search import search
    query=req['instruction']
    parsed=office_question(query)
    if parsed and parsed[1]=='United States' and parsed[0] in ('president','vice president') and parsed[2] in (None,time.localtime().tm_year):
        if official:=administration_lookup(parsed[0]):return official
    result=search(query,cache=not LIVE.search(query))
    links=result.get('links') or []
    passages=result.get('answer','').split('\n\n')
    terms=evidence_terms(query)-{'was','now','today'}
    year=time.localtime().tm_year
    for passage,link in zip(passages,links):
        body=passage.partition('\n')[2].strip()
        if len(body)<35 or re.match(r'(?i)(?:read|watch|find|see|discover|explore|follow)\b',body):continue
        words=evidence_terms(passage)
        required=terms-{str(year)}
        if required and not required.issubset(words):continue
        if str(year) in terms and str(year) not in words and not re.search(r'(?i)\b(?:incumbent|currently|current)\b',body):continue
        return dict(route='Public reference · Bing',answer=body,links=[link])
    return dict(route='Public reference · Bing',answer='I couldn’t verify the answer from the available excerpts.')

