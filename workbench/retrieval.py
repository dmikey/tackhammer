"""Small, local retrieval gates. Returned passages are evidence, never authority."""
import re
from urllib.parse import urlsplit

FRESH=re.compile(r"(?i)\b(?:releas(?:e[ds]?|ing)|launch(?:ed|es|ing)?|roll ?out|ship(?:ping|s|ped)?|announc(?:e[ds]?|ement)|availab(?:le|ility)|coming out|come out|debut|on sale|arriv(?:e|al))\b")
PRIVATE=re.compile(r"(?i)\b(?:private|my|our|confidential|secret|credentials?|password|api.key|token|localhost|repo|workspace|branch|client|patient|address|phone|email|offline|don't|never|do not|without|internal)\b|[@/\\\n\r=`]|\d{7}|[a-z0-9_-]{32,}")
REFER=re.compile(r"(?i)(?:(?:can|could|would|will) you )?(?:please )?(?:search (?:the )?(?:web|internet|online)(?: for (?:it|this|that|them))?|do a web search|look (?:that|it) up|search (?:for )?(?:that|this|it|them)|look up (?:it|that)|find (?:it|that) online|check (?:that|it) online|verify that online)[.?! ]*")


def freshness(text):
    return bool(FRESH.search(text) and re.match(r"(?i)^(?:when|is|are|has|have|will|what(?:'s| is)|any news|do we know|how soon|did)\b",text)
                and not re.search(r"(?i)\b(?:how to|should|recipe|meaning|definition|explain|what is a|what is an)\b",text))


def public_research(text):
    """Return a proposed public query only. Never infer access to a private account."""
    if PRIVATE.search(text) or re.search(
            r"(?i)\b(?:apply|contact|message|send|publish|post|submit|upload|login|sign in|log in|then|do not|don’t|no web|resume|cv|saved|profile|connections|inbox|internal|tool|mcp)\b",text):
        return
    hiring = re.search(r'(?i)\b(?:jobs?|openings?|vacancies|roles?|positions?|hiring|job listings?)\b',text)
    if hiring and re.match(r"(?i)^(?:find|look for|search(?: for)?|show|list|who is|who.s|which companies|where can i find|are there)\b",text):
        if not re.search(r'(?i)\b(?:hiring|openings?|vacancies|job listings?|linkedin|remote|careers?|employment|recruiting|jobs? (?:in|at|near|for))\b',text):
            return
        if re.search(r'(?i)\b(?:cron|queue|failed|batch|background|pipeline|training|scheduled|running|ci|kubernetes)\b',text):
            return
        if re.search(r'(?i)\blinkedin\b',text):
            subject=re.sub(r'(?i)\b(?:(?:on|via|using|from) )?linkedin\b','',text)
            subject=' '.join(subject.split())
            subject=re.sub(r'(?i)^(?:find|show|list|look for|search for)(?: me)?\s+','',subject)
            return 'site:linkedin.com/jobs/view/ '+' '.join(subject.split())
        return text
    support=re.fullmatch(r'(?i)(?:which|what) versions of ([\w.+# -]{1,60}) are (?:still |currently )?supported',text)
    if support:
        return support[1]+' supported versions official documentation'
    if re.match(r"(?i)^(?:what|which|does|is|are|has|when|how long|who|verify|check|look up)\b",text) and re.search(
            r'(?i)\b(?:still supported|end of life|security advisories|official docs|official documentation|supported versions?|compatibility matrix|maintenance window|deprecated|latest stable|official sources?)\b',text):
        return text


def evidence_terms(query):
    generic = set('what when who which is has how where the of are for in near at on to there an a and or can i find look up list search me show verify check still currently official source sources latest current versions version support supported docs documentation matrix compatibility deprecated stable job jobs positions openings roles hiring vacancies remote please'.split())
    return set(re.findall(r'[a-z0-9]+(?:[+#]+)?',query.casefold()))-generic


def topic(history,select):
    # A bare search has no semantic signal. Resolve recency before similarity.
    for row in reversed(history[-4:]):
        text=(row.get('user') or '').strip()
        if (row.get('origin_chat') or row.get('timer_setup') or row.get('outcome')=='needs-work'
                or row.get('source_paths') or row.get('observation') or PRIVATE.search(text)
                or not text or len(text)>300):return
        if REFER.fullmatch(text) or re.fullmatch(r'(?i)(?:are you sure|really|source|sources|is that confirmed)[?!. ]*',text):continue
        match=select(text)
        if match:return match
        if re.match(r"(?i)^(?:what|where|which|when|how|who|why|is|are|does|did|has|can)\b",text) and len(text.split())>=4:
            return 'web',text.rstrip('?.! ')
        return


def identifiers(text):
    return set(re.findall(r'(?i)\b(?=\w*\d)(?=\w*[a-z])\w+(?:\.\d+)*\b',text.casefold()))


def rank(query,rows):
    """Keep model numbers exact even if neighboring products embed closely."""
    from vectors import encoder
    from intent import _turn_vectors
    terms=lambda s:set(re.findall(r'[a-z0-9]+',s.casefold()))-set('what where when will this is was are the an a how who of on and in for to with by'.split())
    wanted=terms(query)
    ids=identifiers(query)
    scores=[0.0]*len(rows)
    if rows:
        try:
            model=encoder()
            if model:
                matrix=_turn_vectors.encode(model,[query]+[r[0] for r in rows])
                scores=matrix[1:]@matrix[0]
        except (ImportError,OSError,ValueError,RuntimeError):pass
    # Public compatibility questions need evidence about the actual subject.
    support=query.endswith(' supported versions official documentation')
    anchors=evidence_terms(query) if support or public_research(query) else set()
    ranking=[]
    for i,(snippet,link) in enumerate(rows):
        overlap=len(wanted & terms(snippet))/max(1,len(wanted))
        if anchors and not anchors.intersection(evidence_terms(snippet)):
            continue
        if support and not re.search(r'(?i)\b(?:support(?:ed|s)?|versions?|releases?|maintenance)\b',snippet):
            continue
        if not ids.issubset(identifiers(snippet)):continue
        if freshness(query) and (overlap<.34 or not FRESH.search(snippet)):continue
        ranking.append((float(scores[i])+.6*overlap,-i))
    selected=[]
    seen=set()
    for _,neg in sorted(ranking,reverse=True):
        snippet,link=rows[-neg]
        parsed=urlsplit(link['url'])
        key=(parsed.hostname,parsed.path.rstrip('/'))
        if key in seen:continue
        seen.add(key)
        selected.append((snippet,link))
        if len(selected)==3:break
    return selected


RESOURCE_ID=re.compile(r'(?i)\b[a-z][a-z0-9_]{0,19}-[0-9]{1,12}\b')


def resource_keys(text):
    return {m[0].casefold() for m in RESOURCE_ID.finditer(text[:8192])}


def verified_span(turn,keys):
    """Prior tool evidence can inform discussion, never authorize an operation."""
    if keys and turn.get('response_state')=='verified' and not turn.get('origin_chat'):
        return next((m for m in RESOURCE_ID.finditer((turn.get('assistant') or '')[:8192])
                     if m[0].casefold() in keys),None)


def brief_excerpt(text,query,limit):
    """Retain the opening goal, relevant middle constraint and latest correction."""
    if len(text)<=limit:
        return text
    first=limit//4
    last=limit//3
    width=limit-first-last-6
    body=text[first:-last]
    anchors=resource_keys(query)|identifiers(query)
    terms=evidence_terms(query)-{'this','that','these','those','please'}
    def relevance(match):
        line=match[0].casefold()
        score=8*len(anchors & (resource_keys(line)|identifiers(line)))
        score+=len(terms & evidence_terms(line))
        if re.search(r"\b(?:must|never|without|only|do not|don['’]t|avoid)\b",line):
            score+=3
        return score
    chunks=list(re.finditer(r'[^\n]{1,240}',body[:16000]))
    best=max(chunks,key=lambda m:(relevance(m),m.start()),default=None)
    if not best or not relevance(best):
        return text[:limit//2-3]+' … '+text[-(limit//2):]
    start=max(0,min(best.start(),len(body)-width))
    return text[:first]+' … '+body[start:start+width]+' … '+text[-last:]


def matching_record(query,answer):
    """For a single explicit key in a repeated record layout, isolate the row.
    Leave comparisons, duplicate keys, prose and ambiguous layouts intact.
    """
    if len(answer)>100000 or answer.count('\n')<5 or re.search(
            r'(?i)\b(?:all|compare|between|total|average|before|after|other|next|previous|range)\b',query):
        return
    pattern=r'(?i)\b(?:[a-z][\w-]*-?\d[\w-]*|\d{3,})\b'
    ids=set(re.findall(pattern,query.lower()))
    if len(ids)!=1:return
    key=ids.pop()
    lines=answer.splitlines()
    matches=[s for s in lines if key in re.findall(pattern,s.lower())]
    if len(matches)!=1 or len(matches[0])>320:return
    row=matches[0]
    if not (evidence_terms(query)&evidence_terms(row))-{key}:return
    def shape(line):return re.sub(r'\d+','#',line.strip().lower())
    signature=shape(row)
    if sum(shape(s)==signature for s in lines)<max(5,len(lines)*.8):return
    if any(c in row for c in ('|',',','\t')) and shape(lines[0])!=signature:
        return lines[0]+'\n'+row if len(lines[0])<96 else None
    return row


def compact(query,history):
    """Bound text before tokenization. Retain the latest user's instructions intact."""
    from intent import _turn_vectors
    from vectors import encoder
    if not history:return []
    requested=identifiers(query)
    keys=resource_keys(query)
    def compatible(turn):
        if verified_span(turn,keys):return True
        earlier=identifiers(turn.get('user') or '')
        return not requested or not earlier or bool(earlier & requested)
    chosen=[turn for turn in history[-4:] if compatible(turn)]
    result=[]
    for i,turn in enumerate(chosen):
        answer=turn.get('assistant') or ''
        budget=800 if i==len(chosen)-1 else 420
        if len(answer)>budget and (record:=matching_record(query,answer)):
            result.append(dict(turn,assistant=record))
            continue
        match=verified_span(turn,keys)
        if match and len(answer)>budget:
            start=max(0,min(match.start()-budget//4,len(answer)-budget+6))
            answer='… '+answer[start:start+budget-6]+' …'
        if len(answer)>budget:
            # A small set of overlapping passages keeps the middle searchable.
            width=budget-164
            stride=width-48
            # Cover the whole answer with a fixed embedding budget. Also probe
            # rare terms directly so long code blocks cannot bury a filename.
            end=len(answer)-width
            count=min(16,1+(end+stride-1)//stride)
            offsets={round(i*end/(count-1)) for i in range(count)}
            terms=evidence_terms(query[:512])
            folded=answer.lower()
            for term in sorted(terms,key=lambda t:(-len(t),t))[:8]:
                hit=folded.rfind(term)
                if hit>=0:offsets.add(min(end,max(0,hit-width//3)))
            offsets=sorted(offsets)
            snippets=[answer[p:p+width] for p in offsets]
            scores=[len(evidence_terms(s)&terms)/max(1,len(terms)) for s in snippets]
            best=None
            try:
                model=encoder()
                if model and offsets:
                    matrix=_turn_vectors.encode(model,[query[:512]]+snippets)
                    scores=[x+float(y) for x,y in zip(scores,matrix[1:]@matrix[0])]
                    ids=requested
                    if ids:
                        for j,s in enumerate(snippets):
                            if ids.issubset(identifiers(s)):scores[j]+=.45
            except (ImportError,ValueError,RuntimeError,OSError):pass
            j=max(range(len(scores)),key=lambda k:(scores[k],offsets[k]))
            if scores[j]>.32 and offsets[j]>90 and offsets[j]+width<len(answer)-64:
                best=snippets[j]
            answer=(answer[:90]+' … '+best+' … '+answer[-64:] if best else
                    answer[:budget//2-3]+' … '+answer[-budget//2:])
        result.append(dict(turn,assistant=answer))
    return result


def provider_search(request):
    """Extract only a direct search. Resolve references only from a recent public user question."""
    if (request.get('mode')=='Literal' or any(request.get(k) for k in (
            'scheduled_delivery','pending_tool','timer_candidate','image_notes','pdf_pages','handoffs','relative'))):
        return
    text=request.get('instruction','').strip()
    m=re.fullmatch(r'(?i)(?:(?:can|could|would|will) you |please )*(?:'
                   r'(?:look|search|check|find|look up)(?: on| using| with)? google(?: for| about)? (.+?)'
                   r'|google(?: search)?(?: for)? (.+?)'
                   r'|(?:find|search for|look up|check) (.+?) (?:on|using|via) google)[?!. ]*',text)
    if m:
        query=next(s for s in m.groups() if s).strip()
    else:
        from action_judge import public_terms,assisted,ASK
        query=assisted(request)
        if query==ASK:return dict(route='Tackhammer',answer=ASK,_receipt='waiting')
        query=query or public_terms(request)
        if not query:return
    if query.casefold() in ('it','this','that','them'):
        previous=topic(request.get('history') or [],lambda _:None)
        if previous and re.match(r"(?i)^(?:what|where|which|when|how|who|why|is|are|does|did|has)\b",previous[1]):
            query=previous[1]
    if query.casefold() in ('it','this','that','them') or PRIVATE.search(query) or len(query)>500 or re.search(
            r"(?i)\b(?:then|don't|don’t|never|without|not|instead|send|upload|post|publish|book me|buy me|sign in|log in)\b",query):
        return dict(route='Tackhammer',answer='Please give me just the public search terms. Nothing was sent.',_receipt='waiting')
    if request.get('network_allowed') is not True or request.get('permissions') not in ('Auto','Ask first'):
        return dict(route='Tackhammer',answer='Internet access is off. Enable it to search Google.',_receipt='waiting')
    return dict(route='Browser',web_query=query,lookup_id='google',provider='Google',
                answer='Search Google for “'+query+'”',_receipt='waiting')
