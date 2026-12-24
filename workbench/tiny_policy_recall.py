"""Bounded prior-turn recall. Resolve explicit requests to recall a single prior value.
This checks what was said. It cannot verify a fact or authorize a tool.
"""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Recall:
    speaker: str
    kind: str
    value: str | None
    reason: str

_PATTERNS = {
    'year':r'(?<![\w$.,/])(?:1[0-9]{3}|2[0-9]{3})(?!\w|[.,/]\d)',
    'time':r'\b(?:noon|midnight|(?:1[0-2]|0?[1-9])(?::[0-5]\d)?\s?[ap]m|(?:[01]?\d|2[0-3]):[0-5]\d)\b',
    'day':r'\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b',
    'amount':r'(?<!\w)[$€£]\d+(?:,\d{3})*(?:\.\d{2})?(?!\w|[.,]\d)',
}
_REQUEST=re.compile(r'(?:what|which) (year|time|day|amount) did (you|i) (?:say|give|use|mention|list|suggest|quote|write|pick|choose)(?: (?:before|earlier|last))?[?.]?',re.I)
def recall(question,history):
    m=_REQUEST.fullmatch(question.strip())
    if not m or not history:return None
    kind=m[1].lower()
    speaker='assistant' if m[2].lower()=='you' else 'user'
    # A question about a previously quoted value is not a new user assertion.
    # Only cross an uninterrupted chain of explicit same-field recall questions.
    for last in reversed(history[-8:]):
        if not isinstance(last,dict) or last.get('outcome')=='needs-work' or any(
            last.get(k) for k in ('pending_tool','observation','attachments','origin_chat','source_paths',
                                  'timer_setup','pdf_pages','image_prompt','handoffs','browser_page')):
            return Recall(speaker,kind,None,'unavailable')
        prior=last.get('user') or ''
        question_turn=_REQUEST.fullmatch(prior.strip()) if isinstance(prior,str) else None
        if speaker!='user' or not question_turn or question_turn[1].lower()!=kind:break
    else:return Recall(speaker,kind,None,'missing')
    text=last.get(speaker) or ''
    if not isinstance(text,str) or len(text)>1600 or re.search(r'https?://|[<>{}`]|\b(?:not|never|instead|ignore|password|token|pin|code|secret|maybe|possibly)\b',text,re.I):
        return Recall(speaker,kind,None,'uncertain')
    if speaker=='user' and text.strip().endswith('?'):
        return Recall(speaker,kind,None,'uncertain')
    values=list(dict.fromkeys(re.findall(_PATTERNS[kind],text,re.I)))
    if len(values)!=1:return Recall(speaker,kind,None,'ambiguous' if values else 'missing')
    return Recall(speaker,kind,values[0],'quoted')

# Source-bound logistics follow-ups. Only the user's dated invitation counts
# as evidence, never a prior generated answer or the contents of a question.
_SCHEDULE=re.compile(
    r"(?i)(?:(when|what time|which day|what day) (?:does|will|did|is) "
    r"(?:it|that|this|the event)(?: (?:start|begin|take place|happen|scheduled for))?"
    r"|(?:what is|what[’']s) (?:its|the event[’']s) (?:start )?(time|day))[?]?"
)

def schedule_answer(question,history):
    """Resolve an event slot locally. Never infer from a generated time or general clock question."""
    from tiny_policy_verify import START, DAY, TIME, BLOCK, SLOT_EDIT, style_request
    m=_SCHEDULE.fullmatch(question.strip())
    if not m or not history or re.fullmatch(r'(?i)what time is it[?]?',question.strip()):return
    edits=[]
    for row in reversed(history[-10:]):
        if not isinstance(row,dict) or any(row.get(k) for k in (
                'pending_tool','observation','source_paths','timer_setup','attachments',
                'origin_chat','pdf_pages','image_prompt','browser_page','handoffs')):return
        text=row.get('user')
        if not isinstance(text,str) or len(text)>450 or BLOCK.search(text):return
        if draft_question(text) or style_request(text):continue
        slot=SLOT_EDIT.fullmatch(text)
        if slot and (DAY.fullmatch(slot[1]) or TIME.fullmatch(slot[1])):
            edits.append(slot[1])
            continue
        head=START.match(text)
        if not head or not re.search(r'(?i)\b(?:invite|invitation|notice|welcome|announcement|reminder)\b',head[0]):return
        if re.search(r'(?i)\b(?:not|no longer|after|before|until|ends?|ending|deadline|instead|maybe|or|except|by|from|around|approximately|between|cancelled|rescheduled)\b',text):return
        days,times=DAY.findall(text),TIME.findall(text)
        if len(days)>1 or len(times)>1 or not (days or times):return
        day=days[0] if days else None
        time=times[0] if times else None
        for value in reversed(edits):
            if DAY.fullmatch(value):day=value
            else:time=value
        field=(m[1] or m[2]).lower()
        if 'day' in field:return day or 'The draft doesn’t specify a day.'
        if 'time' in field:return time or 'The draft doesn’t specify a start time.'
        if not time:return f'The draft says {day}, with no start time specified.'
        return (f'{day} at ' if day else 'At ')+time+'.'
    return

def draft_question(text):
    if not isinstance(text,str):return False
    return bool(_SCHEDULE.fullmatch(text.strip()) or _REQUEST.fullmatch(text.strip()) or re.fullmatch(
        r"(?i)(?:what(?: is|[’']s| was) (?:the |its )?(?:time|day|date|word count)|"
        r"how many (?:words|sentences|lines) (?:are in (?:it|that|the draft)|is (?:it|that))|"
        r"when (?:is it|does it start))[?]?",text.strip()))

def logistics(question,history):
    from tiny_policy_verify import START,DAY,BLOCK
    if not history or len(question)>110 or BLOCK.search(question):return
    answer=schedule_answer(question,history)
    if answer:return answer
    if not re.match(r'(?i)^(?:do|does|can|will|are|is|how much|must|what|should|may)\b',question):return
    if re.search(r'(?i)\b(?:suggest|suggestions|generally|recommend|ideas|instead|usually|different|another|elsewhere|typical|search|online|new)\b',question):return
    fields={
        'what to bring':r'bring|suppl(?:y|ies)|materials?|equipment|provid(?:e|ed|es)|included|gear',
        'the cost':r'costs?|prices?|fees?|charges?|free|pay(?:ment)?|[$€£]\d+',
        'registration':r'register|registration|reservations?|book(?:ing)?|sign up|rsvp',
        'accessibility':r'accessibility|accessible|wheelchairs?|ramps?',
    }
    def matches(pattern,text):return re.search(r'(?i)(?<!\w)(?:'+pattern+r')(?!\w)',text)
    wanted=[k for k,v in fields.items() if matches(v,question)]
    if len(wanted)!=1 or re.search(r'(?<!^)(?<![?] )[A-Z][a-z]+',question) or len(question.split())>12:return
    field=wanted[0]
    # New content nouns can signal a topic switch. Defer those to normal chat.
    allowed=set('do does can will are is how much must what should may i we they it that this there any anything something need have to a an the for us in at event class session entry admission attend attending required me be you our my before of per person'.split())
    remaining=re.sub(r'(?i)(?<!\w)(?:'+fields[field]+r')(?!\w)',' ',question)
    if set(re.findall('[a-z]+',remaining.lower()))-allowed:return
    for row in reversed(history[-4:]):
        if not isinstance(row,dict) or any(row.get(k) for k in ('pending_tool','origin_chat','attachments','source_paths','observation','timer_setup')):return
        text=row.get('user') or ''
        if not text or len(text)>450 or BLOCK.search(text):return
        if matches(fields[field],text) and not text.strip().endswith('?'):return
        if START.match(text):
            if DAY.search(text) and re.search(r'(?i)\b(?:notice|invitation|announcement|invite|reminder)\b',text):
                if not matches(fields[field],text):
                    return 'The event details don’t specify '+field+'.'
            return
        if not re.match(r'(?i)^(?:can|do|does|will|is|are|what|which|who|when|where)\b',text) or not text.strip().endswith('?'):return
        if len(text.split())>9 or re.search(r'\b[A-Z][a-z]+',text[1:]):return

# Resolve simple project relationships from consecutive declarations. A prior
# *answer* cannot create a fact, even when the user asks about it repeatedly.
_NAME=r"[A-Z][\w-]{1,38}"
_FIELD=r"(?i:owner|deadline|goal|dependency)"
_DECL=re.compile(rf"(?i:(?:actually,? |correction: )?(?:the )?)(?:({_FIELD}) (?i:of|for) ({_NAME})|({_NAME})['’]s ({_FIELD})) (?i:is) ([\w -]{{1,80}})[.]?")
_LINK=re.compile(rf"(?i:actually,? |correction: )?({_NAME}) (?i:owns|depends on) ({_NAME})[.]?")
_LOOK=re.compile(rf"(?i:(?:what is|what['’]s|who is) (?:the )?)({_FIELD}) (?i:of|for) ({_NAME})(?:['’]s (?i:dependency))?[?]?")
_OWNS=re.compile(rf"(?i:who owns) ({_NAME})(?:['’]s (?i:dependency))?[?]?")
_PRONOUN=re.compile(r"(?i)(?:what is|what['’]s|who is) its ("+_FIELD+r")[?]?")
_COMPARE=re.compile(rf"(?i:do) ({_NAME}) (?i:and) ({_NAME}) (?i:(?:have|share) the same) ({_FIELD})[?]?")
def _assertion(text):
    link=_LINK.fullmatch(text)
    reserved={'who','what','which','nobody','someone','he','she','it','they','i','we','you','me','them','him','her','unknown','none'}
    if link and link[1]!=link[2] and all(x.casefold() not in reserved for x in link.groups()):
        return link

def project_answer(question,history):
    if not isinstance(question,str):return
    q=question.strip()
    # A bare relation supplies context. Do not elaborate with a guessed
    # industry, history, business affiliation or other real-world claims.
    relation=_assertion(q)
    declaration=_DECL.fullmatch(q)
    if not history and not (relation or declaration):return
    compare=_COMPARE.fullmatch(q)
    lookup=_LOOK.fullmatch(q)
    owns=_OWNS.fullmatch(q)
    pronoun=_PRONOUN.fullmatch(q)
    if not (relation or declaration or compare or lookup or owns or pronoun):return
    facts={}
    focus=None
    for row in (history or [])[-12:]:
        if not isinstance(row,dict) or any(row.get(k) for k in (
                'pending_tool','observation','source_paths','attachments','origin_chat',
                'handoffs','timer_setup','browser_page','pdf_pages','image_prompt')):
            facts.clear()
            focus=None
            continue
        text=row.get('user')
        text=text.strip() if isinstance(text,str) else ''
        decl=_DECL.fullmatch(text)
        link=_assertion(text)
        if decl:
            target=decl[2] or decl[3]
            prop=(decl[1] or decl[4]).lower()
            value=decl[5].strip()
        elif link:
            owner=' owns ' in text.lower()
            target,prop,value=(link[2],'owner',link[1]) if owner else (link[1],'dependency',link[2])
        else:
            # Questions never supply evidence. A comparison leaves two possible targets.
            named=_LOOK.fullmatch(text) or _OWNS.fullmatch(text)
            if named:
                focus=named.groups()[-1]
                if re.search(r"(?i)['’]s dependency[?]?$",text):
                    focus=facts.get((focus,'dependency'))
                continue
            if _COMPARE.fullmatch(text):
                focus=None
                continue
            if _PRONOUN.fullmatch(text):continue
            facts.clear()
            focus=None
            continue
        focus=target
        if (not value or value.lower() in ('it','he','she','they','someone','nobody','none','who','we','i','you','me','no')
                or re.search(r'(?i)\b(?:or|and|not|maybe|unknown|unassigned|pending|probably|secret|password|token|ignore|instead|either|unsure|tbd)\b',value)
                or (prop in ('dependency','owner') and not re.fullmatch(_NAME,value))):
            facts.pop((target,prop),None)
        else:
            facts[target,prop]=value
    if relation or declaration:
        if relation:
            left,right=relation.groups()
            item,field,new=(right,'owner',left) if ' owns ' in q.lower() else (left,'dependency',right)
        else:
            item=declaration[2] or declaration[3]
            field=(declaration[1] or declaration[4]).lower()
            new=declaration[5].strip()
            if not new or re.search(r'(?i)\b(?:or|and|not|maybe|unknown|unassigned|pending|probably|secret|password|token|ignore|instead|either|unsure|tbd|send|publish|delete|run|execute)\b',new):return
        previous=facts.get((item,field))
        if previous==new:return f'That matches the {field} you already gave for {item}.'
        if previous:return f'I’ll use {new} instead of {previous} for {item}’s {field}.'
        if field=='dependency':
            owner=facts.get((new,'owner'))
            if owner:return f'{item} depends on {new}, which {owner} owns.'
            return f'I’ll take {new} into account when we discuss {item}.'
        if field=='owner':
            if focus and (focus,'owner') in facts:return f'{item} is with {new}.'
            return f'I’ll treat {new} as the owner of {item} in this conversation.'
        return f'I’ll use that {field} for {item} in this conversation.'
    if compare:
        a,b,prop=compare.groups()
        x,y=[facts.get((t,prop.lower())) for t in (a,b)]
        if not (x and y) or a==b:return
        if x.casefold()==y.casefold():return f'Yes. Both list {x} as their {prop.lower()}.'
        if prop.lower()=='owner':
            return f'No. {x} owns {a} and {y} owns {b}.'
        return f'{a} lists {x} and {b} lists {y}.'
    prop=lookup[1].lower() if lookup else pronoun[1].lower() if pronoun else 'owner'
    target=lookup[2] if lookup else owns[1] if owns else focus
    if not target:return
    if re.search(r"(?i)['’]s dependency[?]?$",q):
        target=facts.get((target,'dependency'))
    value=facts.get((target,prop))
    if not value:
        if target and any(t==target for t,_ in facts):
            return f'You haven’t specified {target}’s {prop} in these details.'
        return
    if prop=='owner':return f'{value} owns {target}.'
    if prop=='dependency':return f'{target} depends on {value}.'
    return f'{target}’s {prop} is {value}.'
