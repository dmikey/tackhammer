"""Rehydrate a bounded, thread-local working set before prompt compression.

No shared globals or separate user database. Replay from saved user messages,
including after edits/deletions. Never treat assistant text as a binding.
"""
import json
import re
from dataclasses import dataclass, field
from literal_check import calculate
from grounded_result import edit, transform, arithmetic

FORMAT = re.compile(r'(?i)\s*(?:please )?(?:reply|answer|respond|return)(?: with)? (?:only|just) (?:the )?(?:answer|result|number|value)[.!]?$')
REF = re.compile(r'(?i)\b(?:same|previous|that|this|it|then|now|next|still|again|revised|original|result|instead|those|these|each|more|remaining)\b')
RESET = re.compile(r'(?i)^(?:new topic|start over|forget (?:it|that|everything)|ignore (?:previous|the previous))\b')
QUOTED = r"""['"\x60]([^'"\x60\n]{1,160})['"\x60]"""
WORD = re.compile(r'\b\w+\b')

@dataclass
class Frame:
    variables: dict = field(default_factory=dict)
    value: str = ''
    groups: tuple = ()
    counts: dict = field(default_factory=dict)
    answer: str = ''

    def hint(self):
        data = {k:v for k,v in [('counts',self.counts),('variables',self.variables),('text',self.value),
                ('count,group,size,unit',self.groups),('last result',self.answer)] if v}
        return json.dumps(data,ensure_ascii=False) if data else ''


def assign(text, env):
    """Consume only a complete sequence of simple assignments."""
    if text.count('=')==1:
        text=re.sub(r"^[\w ,’'-]{1,100}(?:are|is|as|:)\s+(?=[A-Za-z_]\w*\s*=)",'',text)
    text=re.sub(r'(?i)^(?:(?:in )?python[:,]?\s+)?(?:if |let |given |set )?', '', text)
    parts=re.split(r'(?:,\s*|\s+and (?:then )?|;\s*)(?=[a-zA-Z_]\w*\s*[-+*%]?=)',text)
    if len(parts)>8:
        raise ValueError
    for item in parts:
        m=re.fullmatch(r'([a-zA-Z_]\w{0,30})\s*([-+*%]?)=(?!=)\s*(.+)',item)
        if not m:
            raise ValueError
        key,op,expr=m.groups()
        if op:
            expr=key+op+'('+expr+')'
        env[key]=calculate(expr,env)
        if len(repr(env))>400:
            raise ValueError


def expression(text,old):
    text=text.replace(chr(96),'')
    text=re.sub(r'(?i)what (?:list|tuple|string|integer|value|text|number|sequence) does ', 'what does ',text)
    text=re.sub(r'(?i)(?: in python)?(?:,? without quotes)?\?$', '?', text)
    if re.search(r'(?i)\b(?:javascript|typescript|rust|ruby|java|unless|except|or)\b',text):
        return
    m=re.fullmatch(r'(?i)(.*?)(?:what is|what does|compute|calculate|evaluate)\s+(?:the (?:value|result) of )?(.+?)(?: return| evaluate to| without quotes| from (?:that|the) same \w+)?[?]?',text)
    if not m:
        return
    prefix=m[1].strip(' ,.:')
    prefix=re.sub(r'(?i) (?:runs )?next$','',prefix)
    env=dict(old.variables)
    if '=' in prefix:
        if not REF.search(prefix) and not re.search(r'[-+*%]=',prefix) and not any(re.search(r'\b'+re.escape(k)+r'\b',prefix.split('=',1)[1]) for k in env):
            env={}
        assign(prefix,env)
    elif prefix:
        bind=re.fullmatch(r'(?i)(?:store|save|assign) (?:that|the|this) (?:previous )?result (?:as|to) ([a-z_]\w*)',prefix)
        if bind and old.answer:
            env[bind[1]]=old.value or int(old.answer)
            prefix='now'
        mutation=re.fullmatch(r'(?i)(?:if |when )?(\w+) is (?:then )?(.+)',prefix)
        if mutation:
            key=mutation[1]
            if type(env.get(key))!=int:
                return
            updated=arithmetic(f'What is {env[key]} {mutation[2]}?')
            if updated is None:
                return
            env[key]=int(updated)
        elif not re.fullmatch(r'(?i)(?:now|then|next|(?:with|using) (?:the |those )?(?:same|original|previous) (?:values?(?: of \w+(?: and \w+)?)?|\w+))',prefix):
            return
    if not env:
        return
    expr=m[2].rstrip('?')
    if not any(re.search(r'\b'+re.escape(k)+r'\b',expr) for k in env):
        return
    answer=calculate(expr,env)
    if type(answer) in (tuple,list) and len(repr(answer))<=200:
        return Frame(variables=env,answer=repr(answer))
    if type(answer) in (int,str) and 0<len(str(answer))<=200:
        return Frame(variables=env,answer=str(answer),value=answer if type(answer)==str else '')


def words(text,old):
    source=old.value
    simple=edit(text,source) or transform(text,source)
    if simple:
        return simple
    m=re.fullmatch(r'(?i)(?:what (?:does|is) |(?:please )?)(?:the (?:previous )?result (?:of )?)?'+QUOTED+
                   r'(?: become if| with) '+QUOTED+r' (?:is )?replaced (?:by|with) '+QUOTED+r'\?', text)
    if m and m[1].count(m[2])==1:
        return m[1].replace(m[2],m[3])
    m=re.fullmatch(r'(?i)what (?:string )?results? when '+QUOTED+r' is replaced (?:with|by) '+QUOTED+r' in '+QUOTED+r'\?',text)
    if m and m[3].count(m[1])==1:
        return m[3].replace(m[1],m[2])
    if not source or not REF.search(text):
        return
    case=re.search(r'(?i)\b(upper|lower)case[d]?\b',text)
    if not case or re.search(r'(?i)\b(?:not|except|and|unless)\b',text):
        return
    fn=str.upper if case[1].lower()=='upper' else str.lower
    position=re.search(r'(?i)\b(first|second|third|fourth|last) word\b',text)
    if position:
        index={'first':0,'second':1,'third':2,'fourth':3,'last':-1}[position[1].lower()]
        token=list(WORD.finditer(source))[index]
        return source[:token.start()]+fn(token[0])+source[token.end():]
    if re.fullmatch(r'(?i)what is (?:the |that )(?:previous )?(?:result|text|phrase) in (?:upper|lower)case\?',text):
        return fn(source)


def grouped(text,old):
    from grounded_result import _WORDS
    s=re.sub(r'\b(?:'+'|'.join(_WORDS)+r')\b',lambda m:str(_WORDS.index(m[0])),text.lower())
    m=re.fullmatch(r'(?:there are |i have |we have )?(\d{1,7}) (\w+) (?:each (?:contain|hold)|(?:of|with|containing)) (\d{1,7}) (\w+)(?: each)?[.] (?:how many|what is the total number of) (\w+)(?: are there)?(?: in total| altogether)?\?',s)
    if m and m[4]==m[5]:
        return int(m[1]),m[2],int(m[3]),m[4]
    if old.groups:
        count,group,size,unit=old.groups
        change=re.search(r'\b(\d{1,7}) (\w+) (?:are )?(added to|removed from) each (\w+)\b',s)
        if (change and change[2]==unit and group.rstrip('s')==change[4].rstrip('s')
                and len(re.findall(r'\d+',s))==1 and ('total' in s or 'how many '+unit in s)
                and not re.search(r'\b(not|except|before|and|or)\b',s)):
            size+=int(change[1])*(1 if change[3]=='added to' else -1)
            if size>=0:
                return count,group,size,unit


def ledger(text,old):
    """Preserve ordering and total when moving units between named buckets."""
    series=re.findall(r'\b[A-Za-z]\w{0,24}:\d{1,9}(?:,[A-Za-z]\w{0,24}:\d{1,9}){1,10}\b',text)
    if len(series)>1 or not re.search(r'(?i)\bsame format\b',text):
        return
    counts=old.counts.copy()
    if series:
        items=[item.split(':') for item in series[0].split(',')]
        counts={k:int(v) for k,v in items}
        if len(counts)!=len(items):
            return
        text=text.replace(series[0],'')
    if not counts or len(re.findall(r'\b\d+\b',text))!=1 or re.search(r'(?i)\b(?:not|except|before)\b',text):
        return
    m=re.search(r'(?i)\b(\d{1,8}) (?:\w+ )?(?:are )?(?:(?:move|moved|transferred) from (\w+) to|(added to|removed from)) (\w+)\b',text)
    if not m or m[4] not in counts:
        return
    delta=int(m[1])
    if m[2]:
        if m[2] not in counts or counts[m[2]]<delta:
            return
        counts[m[2]]-=delta
    counts[m[4]]+=-delta if (m[3] or '').lower()=='removed from' else delta
    if min(counts.values())>=0:
        return Frame(counts=counts,answer=','.join(f'{k}:{v}' for k,v in counts.items()))


def step(prompt,old):
    if len(prompt)>600:
        return Frame()
    text=FORMAT.sub('',prompt).strip()
    try:
        counts=ledger(text,old)
        if counts:
            return counts
        expr=expression(text,old)
        if expr:
            return expr
        selected=sequence_operation(text,old)
        if selected:
            return selected
        value=pipeline(text,old.value) or words(text,old)
        if value and len(value)<=240:
            return Frame(value=value,answer=value)
        allocation=distribution(text,old)
        if allocation:
            return allocation
        groups=grouped(text,old)
        if groups:
            return Frame(groups=groups,answer=str(groups[0]*groups[2]))
        number=arithmetic(text,old.answer if old.answer.isdecimal() else None)
        if number:
            return Frame(answer=number)
    except (TypeError,ValueError,KeyError,IndexError,SyntaxError,RecursionError,ArithmeticError):
        pass
    return Frame()


def resolve(prompt,history):
    state=Frame()
    for pair in history[-32:]:
        text=pair.get('user') or ''
        if (not isinstance(text,str) or RESET.search(text) or pair.get('timer_setup')
                or pair.get('outcome')=='needs-work' or not pair.get('assistant')):
            state=Frame()
            continue
        next_state=step(text,state)
        if next_state.answer:
            state=next_state
        elif not re.fullmatch(r'(?i)(thanks|thank you|ok|got it|great)[.! ]*',text):
            state=Frame()
    current=step(prompt,state)
    relevant=REF.search(prompt) or any(re.search(r'\b'+re.escape(k)+r'\b',prompt) for k in state.variables)
    hint=state.hint() if relevant else ''
    return hint[:500],current.answer if FORMAT.search(prompt) and current.answer else None


def pipeline(text,previous):
    """Apply all supported edit clauses in order or abstain on the entire edit."""
    source=previous
    text=re.sub(r'(?i)(?:,? (?:leaving|and keep) the (?:rest|other words) (?:unchanged|as written)| without changing anything else)$','',text)
    label=re.fullmatch(r'(?i)[\w ]{1,80}(?:reads|says|is|named|:)\s*'+QUOTED+r'[.]\s*(.+)',text)
    if label:
        source,text=label.groups()
    elif not source or not REF.search(text):
        return
    text=re.sub(r'(?i)^(?:in|on|using|for) (?:the |that )?(?:result|text|phrase|string|title|word|label),\s*','',text)
    steps=re.split(r'(?i)\s+(?:and then|then|and)\s+|;\s*',text.rstrip('.'))
    if not 1<=len(steps)<=5 or not source or not source.isascii():
        return
    for action in steps:
        if re.fullmatch(r'(?i)(?:keep|leave) (?:the )?(?:rest|others?) unchanged',action):
            continue
        if re.fullmatch(r'(?i)capitalize (?:only )?the first letter(?: of (?:the|that) \w+)?',action):
            source=source[:1].upper()+source[1:]
            continue
        match=re.fullmatch(r'(?i)(?:replace|change|swap) '+QUOTED+r' (?:with|to|by|for) '+QUOTED,action)
        if match and source.count(match[1])==1:
            source=source.replace(*match.groups())
            continue
        if re.fullmatch(r'(?i)(?:title[ -]?case (?:it|the result)|capitalize (?:only )?the first letter of (?:each|every) word)',action):
            source=WORD.sub(lambda m:m[0][0].upper()+m[0][1:],source)
            continue
        target=re.fullmatch(r'(?i)(?:replace|change|convert|set|put|make) (?:only )?(?:the )?(first|last|second|third|fourth)(?: (two|three|four|\d+))? words? (?:with|to|in) (.+)',action)
        if target:
            pos,num,operation=target.groups()
            tokens=list(WORD.finditer(source))
            count=int(num) if num and num.isdecimal() else {None:1,'two':2,'three':3,'four':4}[num]
            index={'first':0,'second':1,'third':2,'fourth':3,'last':len(tokens)-count}[pos.lower()]
            if index<0 or count<1 or index+count>len(tokens):
                return
            start,end=tokens[index].start(),tokens[index+count-1].end()
            literal=re.fullmatch(QUOTED,operation)
            replacement=literal[1] if literal else {'uppercase':str.upper,'lowercase':str.lower}[operation.lower()](source[start:end])
            source=source[:start]+replacement+source[end:]
            continue
        whole=re.fullmatch(r'(?i)(?:put|convert|change|make|set) (?:it|(?:the )?(?:entire|full|whole) [\w ]{1,30}) (?:(?:in|to) )?(uppercase|lowercase)',action)
        if whole:
            source=source.upper() if whole[1].lower()=='uppercase' else source.lower()
            continue
        return
    return source


def distribution(text,old):
    """Distinguish changes of quantity, group count and per-group allocation."""
    from grounded_result import _WORDS
    s=re.sub(r'\b(?:'+'|'.join(_WORDS)+r')\b',lambda m:str(_WORDS.index(m[0])),text.lower())
    s=re.sub(r"what(?:'s| is) the total (\w+) count\?",r'how many \1s?',s)
    story,sep,question=s.partition('how many ')
    if not sep or not question.endswith('?') or re.search(r'\d',question) or re.search(r'[-+/%]|\d[.,]\d|\b(?:except|not|half|twice|extra)\b',s):
        return
    matches=list(re.finditer(r'\b(\d{1,8}) (?:of (?:those|the) |more )?([a-z]+)\b',story))
    if len(matches)!=len(re.findall(r'\d+',story)) or len(matches) not in (1,2):
        return
    if not question[:-1].strip():
        return
    unit=question.split()[0]
    a,b=matches[0],matches[-1]
    x,y=int(a[1]),int(b[1])
    each=bool(re.search(r'\b(?:each|per)\b',question))
    group=b[2]
    if len(matches)==1 and old.groups and unit==old.groups[3] and not each:
        count,container,size,_=old.groups
        movement=re.fullmatch(r'(?:i |we )?(give away|remove|lose|sell|buy|add|receive) \d+ (?:full |whole )?(\w+)[.]? ?',story)
        if movement and movement[2].rstrip('s')==container.rstrip('s'):
            count+=x*(1 if movement[1] in ('buy','add','receive') else -1)
            if count>=0:
                return Frame(groups=(count,container,size,unit),answer=str(count*size))
    if re.search(r'\b(?:equally|evenly)\b',story) and each and y:
        total=old.groups[0]*old.groups[2] if old.groups and old.groups[3]==unit else None
        if len(matches)==2 and a[2]==unit:
            between=story[a.end():b.start()]
            if re.search(r'\b(?:removed|lost|sold|checked out|taken|used|given away)\b',between):
                if total is None:
                    return
                total-=x
            elif not old.groups and re.search(r'\b(?:divide\w*|split\w*|share\w*|distribute\w*)\b',between):
                total=x
            else:
                return
        elif len(matches)!=1:
            return
        if total is None or total<0 or total%y:
            return
        count,size=y,total//y
    elif not each and len(matches)==2:
        between=story[a.end():b.start()].strip()
        if unit==a[2] and re.fullmatch(r'(?:in|into|for|on) each of',between):
            count,size=y,x
        elif unit==b[2] and (between in ('each have','each hold','each contain','of') or (between in ('with','containing') and re.search(r'\beach\b',story[b.end():]))):
            count,size,group=x,y,a[2]
        else:
            return
    elif old.groups and not each and len(matches)==1 and unit==old.groups[3] and group==old.groups[1]:
        count,_,size,_=old.groups
        if not re.search(r'\bsame\b|\beach\b',story):
            return
        if re.search(r'\b(?:add|adds|added|more|additional)\b',story):
            count+=x
        elif re.search(r'\b(?:fewer|removed|removes)\b',story) and count>=x:
            count-=x
        else:
            return
    else:
        return
    return Frame(groups=(count,group,size,unit),answer=str(size if each else size*count))


def sequence_operation(text,old):
    """Project a slice or reduce part of a bound sequence."""
    if old.answer and old.answer.startswith(('[','(')):
        values=calculate(old.answer,{})
        if isinstance(values,(tuple,list)) and all(type(v)==int for v in values):
            aggregate=re.fullmatch(r'(?i)(?:what is |compute |find |calculate )?(?:the )?(sum|maximum|minimum|length|total|count)(?: of [\w ]{1,40} in| of)? (?:this|that|the previous) (?:slice|tuple|list|result|sequence)[.?]?',text)
            if aggregate:
                fn={'sum':sum,'maximum':max,'minimum':min,'length':len,'total':sum,'count':len}[aggregate[1].lower()]
                return Frame(answer=str(fn(values)))
    ordinal={'first':1,'second':2,'third':3,'fourth':4,'fifth':5,'other':2}
    stride=re.fullmatch(r'(?i)(?:take|keep|select|return) every (\w+) (character|letter|word) (?:from|of|in) (?:that|the|this) (?:result|text|string)(?:,? starting (?:with|at) (?:the )?(\w+))?(?:[.] (?:omit|without) quotes)?[.]?',text)
    if stride and old.value:
        step=ordinal[stride[1].lower()]
        offset=ordinal[(stride[3] or 'first').lower()]-1
        if step<2 or offset>=step:
            return
        kind=stride[2].lower()
        if kind=='letter' and not old.value.isalpha():
            return
        out=' '.join(old.value.split()[offset::step]) if kind=='word' else old.value[offset::step]
        return Frame(value=out,answer=out)
    aggregate=re.fullmatch(r'(?i)(?:(subtract|add) )?(?:the )?(?:sum|total)(?: (?:length|value|duration))? of (?:the )?(first|last) (\w+) (\w+)(?: (from|to) (?:that|the) result)?[.?]?',text)
    if aggregate:
        from grounded_result import _WORDS
        seq=old.variables[aggregate[4]]
        n=int(aggregate[3]) if aggregate[3].isdecimal() else _WORDS.index(aggregate[3])
        if not isinstance(seq,(list,tuple)) or not 0<n<=len(seq):
            return
        answer=sum(seq[:n] if aggregate[2].lower()=='first' else seq[-n:])
        if aggregate[1] or aggregate[5]:
            op=(aggregate[1].lower(),aggregate[5]) if aggregate[1] else None
            if op not in [('subtract','from'),('add','to')]:
                return
            answer=int(old.answer)+(answer if op[0]=='add' else -answer)
        return Frame(variables=old.variables,answer=str(answer))

# Recompute only when the original question explicitly counts like units,
# every binding is unique, and the whole edit is a replacement.
_TOTAL_ONLY=re.compile(r'(?i)^(?:please )?(?:give|return|show|provide|report|reply with|answer with) (?:only |just )?(?:the )?(?:new |updated |corrected |revised )?(?:total|sum|number|count)(?: alone| only)?[.!]?$')
_REPLACE_COUNT=re.compile(r'(?i)(?:correct|change|update|set|revise|adjust) (?:the )?([a-z][a-z -]{0,48}?)(?: count| quantity)? (?:to|as) (\d{1,9})')
def corrected_total(prompt,history):
    if not history or len(prompt)>320:return
    def edit_parts(s):
        parts=re.split(r'[.;,]\s*',s.strip().rstrip('.!'),maxsplit=1)
        m=_REPLACE_COUNT.fullmatch(parts[0])
        if m and (len(parts)==1 or _TOTAL_ONLY.fullmatch(parts[1])):return m
    if not edit_parts(prompt) or not re.search(r'(?i)\b(?:alone|only|just)\b',prompt):return
    changes=[edit_parts(prompt)]
    for turn in reversed(history[-8:]):
        if any(turn.get(k) for k in ('timer_setup','origin_chat','attachments','source_paths')):return
        text=turn.get('user')
        if not isinstance(text,str) or len(text)>600 or RESET.search(text):return
        previous=edit_parts(text)
        if previous:
            changes.append(previous)
            continue
        break
    else:return
    sentence=re.fullmatch(r'(?i)(?:[a-z ]{1,48} (?:counted|have|has|had|contains|contain|logged|recorded|received)|there are|there were) (.+?)\.\s*(?:how many ([a-z]+)(?: (?:were counted|are there|in total|altogether|were recorded|were logged))?(?:, regardless of [a-z ]+)?|what is the total number of ([a-z]+))\?',text.strip())
    if not sentence or re.search(r'(?i)\b(?:not|no|never|only|minus|excluding|except|lost|before|after|if|without|neither|another|per|each)\b',text):return
    unit=(sentence[2] or sentence[3]).lower()
    def singular(s):
        return s[:-1] if s.endswith('s') and not s.endswith('ss') else s
    counts={}
    for part in re.split(r',\s*(?:and )?| and ',sentence[1].lower()):
        item=re.fullmatch(r'(\d{1,9}) ([a-z]+(?:[ -][a-z]+){0,2}) ([a-z]+)',part)
        if not item or singular(item[3])!=singular(unit):return
        label=item[2].replace('-',' ')
        if label in counts:return
        counts[label]=int(item[1])
    if len(counts)<2:return
    for change in reversed(changes):
        key=change[1].lower().replace('-',' ')
        if key not in counts and singular(key.split()[-1])==singular(unit):
            key=key.rpartition(' ')[0]
        if key not in counts:return
        counts[key]=int(change[2])
    return str(sum(counts.values()))
