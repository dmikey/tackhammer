"""Replay only complete, unambiguous rate and unit-price requests. Never parse assistant text."""
import re
from decimal import Decimal, ROUND_HALF_UP

_SMALL='zero one two three four five six seven eight nine ten eleven twelve'.split()
_NUM=r'(?:[0-9]{1,8}|'+'|'.join(_SMALL)+')'
_LABEL=r'[a-z]+(?: [a-z]+){0,2}'
_SEND=r'(?:sent|issued|distributed|delivered|tested|inspected|surveyed|contacted|invited|processed)'
_OUTCOME=r'(?:registered|attended|responded|replied|passed|failed|converted|subscribed|participated|accepted|completed|clicked|opened|enrolled)'
_PRICE=r'[0-9]{1,7}(?:\.[0-9]{1,2})?'
_PREFIX=r'(?:(?:the|our|my) )?'
_VERB=r'(?:sold|bought|purchased|ordered)'
_ACTION=r'(?:give|return|show|reply with|what (?:is|was)|calculate|compute|find)'
_FORMAT=rf'{_ACTION} (?:(?:just|only|the|new|corrected|updated|latest|total) )*'
def number(s):
    return int(s) if s.isdigit() else _SMALL.index(s)

def _rate(facts,goal,changes):
    m=re.fullmatch(rf'{_LABEL} ({_SEND}) ({_NUM}) ({_LABEL})(?:,? and |, |\. )({_NUM}) (?:({_LABEL}) )?({_OUTCOME})',facts)
    if not m:return
    verb,n,unit,k,people,event=m.groups()
    if any(x in facts.split() for x in ('not','never','only','about','approximately','more','fewer','less','another','additional','of','each','per','nearly')):return
    if not re.fullmatch(_FORMAT+r'(?:(?:[a-z]+ )?rate(?: as a percentage)?|percentage)',goal):return
    # A named rate must describe the observed event.
    stem=event[:4]
    named=re.fullmatch(_FORMAT+r'([a-z]+) rate(?: as a percentage)?',goal)
    if named and not named[1].startswith(stem) and named[1] not in ('total','the'):return
    base,success=number(n),number(k)
    if not 0<=success<=base or not base:return
    if re.search(r'\b(?:every|except|unless|instead|additional|extra|another|or|minus|plus|less|between|both|neither)\b',facts):return
    if people and set(people.split()) & {'new','former','also','out','instead','were','had','already','previously'}:return
    places=None
    for change in changes:
        parts=re.split(r'[.;]\s+',change)
        places=None
        if len(parts)>1:
            fmt=re.fullmatch(_FORMAT+rf'(?:percentage|rate)(?: rounded to ({_NUM}) decimal places?)?(?:,? (?:nothing else|alone|only))?',parts[-1])
            if fmt:
                parts.pop()
                if fmt[1]:places=number(fmt[1])
        if len(parts)>1 and re.fullmatch(_LABEL+r' (?:had|has|contained|contains) (?:duplicates|errors|mistakes|duplicate entries|duplicate rows)',parts[0]):parts.pop(0)
        if len(parts)>1 and re.fullmatch(r'same '+stem+r'[a-z]+',parts[-1]):
            if not re.search(r'\b'+verb+r'\b',parts[0]):return
            parts.pop()
        if len(parts)!=1:return
        correction=re.sub(r'^(?:actually,? |correction: |we |they |i )+','',parts[0])
        replaced=re.fullmatch(rf'{verb} ({_NUM}) {unit}',correction)
        result=re.fullmatch(rf'({_NUM})( more)? (?:{people+" " if people else ""}){event}(?: after that)?',correction)
        if replaced:base=number(replaced[1])
        elif result:success=number(result[1])+(success if result[2] else 0)
        else:return
        if not base or success>base:return
    if places is not None and places>6:return
    value=Decimal(success)*100/base
    if places is None:
        if value!=value.quantize(Decimal('.000001')):return
        return format(value.normalize(),'f')+'%'
    return format(value.quantize(Decimal(1).scaleb(-places),rounding=ROUND_HALF_UP),'f')+'%'

def _sales(facts,goal,changes):
    if re.search(r'\b(?:if|or|excluding|including|minus|plus|each|every)\b',re.sub(r'\$[0-9.]+ each\b','',facts)):return
    if not re.fullmatch(_FORMAT+r'(?:revenue|sales|cost|spending|amount|proceeds)',goal):return
    lines={}
    verb=None
    item=None
    for part in re.split(r',? and |, |; ',facts):
        m=re.fullmatch(rf'{_PREFIX}({_LABEL}) ({_VERB}) ({_NUM})(?: ({_LABEL}))? (?:at|for) \$({_PRICE})(?: each| apiece)?',part)
        if not m:return
        label,v,n,product,price=m.groups()
        if 'for $' in part and not part.endswith((' each',' apiece')):return
        if label in lines or (verb and v!=verb) or (item and product and product!=item):return
        if set(part.split())&{'not','never','around','about','roughly','almost','eachday','more','other','another','extra','per','only','over','under'}:return
        verb=v
        item=item or product
        lines[label]=(number(n),Decimal(price))
    if not 2<=len(lines)<=8:return
    if verb=='sold' and re.search(r'cost|spending',goal):return
    if verb!='sold' and re.search(r'revenue|sales|proceeds',goal):return
    for change in changes:
        parts=re.split(r'[.;]\s+',change)
        if len(parts)>1 and re.fullmatch(_FORMAT+r'(?:dollar amount|amount|revenue|total|cost|sales)(?: alone| only)?',parts[-1]):parts.pop()
        if len(parts)>1 and re.fullmatch(r'keep (?:the )?(?:unit )?prices (?:fixed|unchanged|the same)',parts[-1]):parts.pop()
        if len(parts)!=1:return
        m=re.fullmatch(rf'(?:actually,? |correction: )?{_PREFIX}({_LABEL}?) (?:actually |really )?{verb} ({_NUM})(?: ({_LABEL}))?',parts[0])
        if not m:return
        label,n,product=m.groups()
        matches=[key for key in lines if key==label or key.startswith(label+' ')]
        if len(matches)!=1 or (product and (not item or not (' '+item).endswith(' '+product))):return
        key=matches[0]
        lines[key]=(number(n),lines[key][1])
    value=sum(n*price for n,price in lines.values())
    return '$'+format(value,'.0f' if value==int(value) else '.2f')

def replay(prompt,history):
    if not isinstance(prompt,str) or len(prompt)>450:return
    direct=calculate(prompt,[])
    if direct is not None:return direct
    changes=[]
    for turn in reversed(history[-6:]):
        if any(turn.get(k) for k in ('timer_setup','origin_chat','source_paths','attachments','observation')):return
        initial=turn.get('user')
        if not isinstance(initial,str) or len(initial)>450 or len(prompt)>350:return
        change=prompt.lower().strip().rstrip('.?')
        if not re.search(r'\b'+_NUM+r'\b',change):return
        changes.insert(0,change)
        prompt=initial
        answer=calculate(initial,changes)
        if answer is not None:return answer

def calculate(initial,changes):
    text=initial.lower().strip().rstrip('.?')
    for match in re.finditer(r'[.?]\s+',text):
        facts,goal=text[:match.start()],text[match.end():]
        if not re.match(_ACTION+' ',goal):continue
        answer=(_sales if '$' in facts else _rate)(facts,goal,changes)
        if answer is not None:return answer
