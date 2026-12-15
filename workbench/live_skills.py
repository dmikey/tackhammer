"""Built-in, typed lookup capabilities. No project-supplied executable handlers."""
from dataclasses import dataclass
import re
from typing import Callable
import web_search
import conditions_skill


@dataclass(frozen=True)
class Lookup:
    provider: str
    match: Callable
    run: Callable
    plan: str
    missing: str
    followup: Callable = lambda text: None
    automatic: bool = False


def timely(text):
    if re.match(r"(?i)^(?:what(?:'s| is| are)|show me|find|check|look up|who won|when is) ",text) and re.search(
            r"(?i)\b(?:latest|current|today.s|live|right now|this week|tomorrow|tonight|forecast|yesterday)\b",text):
        return text


SKILLS = {
    conditions_skill.ID: conditions_skill.register(Lookup),
    'web': Lookup('Bing',timely,lambda query:web_search.search(query),
                  'Search public sources and check the returned links','What should I search for?')
}


def select(text,pending=None):
    from tool_discovery import ADDRESSEE,clean_query
    if len(text)>500 or text.startswith('/') or any(ord(c)<32 for c in text):return
    query=clean_query(text).replace('’',"'")
    question=re.sub(r'^'+ADDRESSEE,'',query,flags=re.I)
    question=' '.join(question.split())
    if re.search(r"(?i)\b(?:no web|without|never|do not|don't|offline|secret|password|token|repo|workspace|codebase|installed|file|project|function|code|test|private|my|our|git|commits?|changes|branch|tasks?)\b",question):
        return
    for key,skill in SKILLS.items():
        value=skill.match(question)
        if value is not None:return key,value
    if pending in SKILLS:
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
        if not match:return
        key,query=match
    skill=SKILLS[key]
    progress('Plan · '+skill.plan)
    if not network:
        return dict(answer='Internet access is off. I cannot check live information offline.',route='Tackhammer')
    if not query:
        return dict(answer=skill.missing,route='Tackhammer',pending_tool=key)
    auto=skill.automatic and request.get('permissions')=='Auto' and not request.get('pending_tool')
    if not approved and not auto:
        return dict(answer='Review the query before sending it to '+skill.provider+'.',
                    route='Tackhammer',lookup_id=key,provider=skill.provider,web_query=query)
    progress('Contacting '+skill.provider)
    try:
        result=skill.run(query)
    except (OSError,ValueError,KeyError,TypeError):
        return dict(answer=skill.provider+' lookup failed. No result was verified.',route=skill.provider)
    if not result.get('links') or not result.get('answer'):
        progress('No verified result · waiting for clarification')
        return dict(answer=result.get('answer') or skill.missing,route=skill.provider,pending_tool=key)
    progress('Received results from '+skill.provider)
    return result
