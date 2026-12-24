"""Built-in, typed lookup capabilities. No project-supplied executable handlers."""
from dataclasses import dataclass
import re
from typing import Callable
import web_search
import conditions_skill
import clock_skill


@dataclass(frozen=True)
class Lookup:
    provider: str
    match: Callable
    run: Callable
    plan: str
    missing: str
    followup: Callable = lambda text: None
    automatic: bool = False
    local: bool = False
    summarize: bool = False


def headlines(text):
    # Only unqualified requests can use the fixed national front page.
    if re.fullmatch(r"(?i)(?:(?:get|show|give|bring|find|fetch|list|tell|read)(?: me)? |what(?:'s| are| is) |search (?:the web )?for )?"
                    r"(?:the )?(?:today(?:'s)? )?(?:(?:top|biggest|latest|breaking|current|main) )?(?:\d{1,2} )?"
                    r"(?:news(?: stories| headlines)?|headlines|top stories|stories)(?: (?:for |of )?(?:today|the day|right now))?",text
                    ) and re.search(r'(?i)\b(?:news|headlines|top)\b',text):
        return text


def timely(text):
    from retrieval import freshness,PRIVATE,public_research
    proposal=public_research(text)
    if proposal and len(proposal)<=500:
        return proposal
    if freshness(text) and not PRIVATE.search(text):return text
    if re.match(r"(?i)^(?:what(?:'s| is| are)|show me|get me|give me|fetch|list|find|check|look up|who won|when is) ",text) and re.search(
            r"(?i)\b(?:latest|current|today(?:'s)?|live|right now|this week|tomorrow|tonight|forecast|yesterday)\b",text):
        return text


SKILLS = {
    'clock': clock_skill.register(Lookup),
    conditions_skill.ID: conditions_skill.register(Lookup),
    'headlines': Lookup('Google News',headlines,lambda query:web_search.headlines(query),
                        'Read the US headlines feed and check publication times','Which headlines?',automatic=True),
    'web': Lookup('Bing',timely,lambda query:web_search.search(query,cache=True),
                  'Search public sources and check the returned links','What should I search for?')
}


def select(text,pending=None):
    from tool_discovery import ADDRESSEE,clean_query
    if len(text)>500 or text.startswith('/') or any(ord(c)<32 for c in text):return
    query=clean_query(text).replace('’',"'")
    question=re.sub(r'^'+ADDRESSEE,'',query,flags=re.I)
    question=' '.join(question.split())
    restricted = re.search(r"(?i)\b(?:no web|without|never|do not|don't|offline|secret|password|token|repo|workspace|codebase|installed|file|project(?! (?:management|manager)\b)|function|code|test|private|my|our|git|commits?|changes|branch|tasks?)\b",question)
    for key,skill in SKILLS.items():
        if restricted and not skill.local:continue
        value=skill.match(question)
        if value is not None:return key,value
    if not restricted and pending in SKILLS:
        value=SKILLS[pending].followup(question)
        if value:return pending,value


def dispatch(request,network,progress):
    approved=request.get('operation')=='lookup'
    if approved:
        key=request.get('lookup_id')
        if key not in SKILLS or request.get('online_approved') is not True:
            raise ValueError('Approve the selected lookup first.')
        query=request['instruction']
    else:
        match=select(request['instruction'].strip(),request.get('pending_tool'))
        from retrieval import REFER,topic
        if not match and REFER.fullmatch(request['instruction'].strip()):
            match=topic(request.get('history') or [],select)
            if not match or SKILLS[match[0]].local or not match[1]:
                return dict(answer='What should I search the web for?' if network else 'Internet access is off.',
                            route='Tackhammer',pending_tool='web' if network else None)
        if not match:
            text=request['instruction'].strip()
            if (not request.get('pending_tool') and re.match(r"(?i)^(?:what (?:is|are)|how (?:do|does)|why (?:do|does)|define|explain)\b",text)
                    and not re.search(r"(?i)\b(?:this|that|these|those|it|you|we|code|project|file|write|create|summarize|example|poem|story|without|no web|no internet|based on|then)\b",text)):
                from public_evidence import recall
                if cached:=recall(text):
                    progress('Found a saved public source')
                    return cached
            return
        key,query=match
    skill=SKILLS[key]
    from plan_review import check as review_step
    review_step('Plan · '+skill.plan)
    progress('Plan · '+skill.plan)
    if not network and not skill.local:
        if key=='web' and query:
            from public_evidence import recall
            if cached:=recall(query):
                progress('Found a saved public source')
                return cached
        return dict(answer='Internet access is off. I cannot check live information offline.',route='Tackhammer')
    if not query:
        return dict(answer=skill.missing,route='Tackhammer',pending_tool=key)
    auto=skill.automatic and not (not approved and REFER.fullmatch(request['instruction'].strip())) and request.get('permissions')=='Auto' and not request.get('pending_tool')
    if not skill.local and not approved and not auto:
        return dict(answer='Review the query before sending it to '+skill.provider+'.',
                    route='Tackhammer',lookup_id=key,provider=skill.provider,web_query=query)
    progress(('Reading ' if skill.local else 'Contacting ')+skill.provider)
    try:
        result=skill.run(query)
    except (OSError,ValueError,KeyError,TypeError):
        progress('Lookup failed')
        return dict(answer=skill.provider+' lookup failed. No result was verified.',route=skill.provider)
    if (not skill.local and not result.get('links')) or not result.get('answer'):
        progress('No verified result · waiting for clarification')
        return dict(answer=result.get('answer') or skill.missing,route=skill.provider,pending_tool=key)
    if key=='web':
        progress('Checked '+str(len(result['links']))+' source links for relevance')
    else:
        progress('Received results from '+skill.provider)
    if skill.summarize:result['_summarize']=True
    return result
