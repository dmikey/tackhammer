"""Verify short final-only answers from explicit operands. No model text execution."""
import re

_FORMAT = re.compile(r'(?i)\s*(?:reply|respond|answer) with (?:just |only )(?:the )?(?:result|answer|number)[.!]?$')
_WORDS = 'zero one two three four five six seven eight nine ten eleven twelve'.split()
_NUMBER = re.compile(r'\b(?:[0-9]{1,8}|'+'|'.join(_WORDS)+r')\b')


def edit(text, previous):
    command = _FORMAT.sub('', text).strip()
    action, colon, value = command.partition(': ')
    if not colon:
        action, value = command.rstrip('.'), previous
    if not value or len(value)>400 or '\n' in value:
        return None
    action = re.sub(r'(?i)^(?:please |now )+', '', action)
    target = r'(?:this|that|the) (?:entire )?(?:revised )?(?:text|sentence|word|result|string)'
    if not colon and not re.search(r'(?i)\b(?:revised|result|previous|that)\b',action):
        return None
    replace = re.fullmatch(r'(?i)replace (\w+) with (\w+) in '+target,action)
    if replace:
        pattern = r'\b'+replace[1]+r'\b'
        if len(re.findall(pattern,value))==1:
            return re.sub(pattern,replace[2],value)
    case = re.fullmatch(r'(?i)(upper|lower)case '+target,action)
    if case:
        return value.upper() if case[1].lower()=='upper' else value.lower()
    remove = re.fullmatch(r'(?i)remove the (?:last|final|trailing) (period|comma|colon|character) from '+target,action)
    if remove and value.endswith({'period':'.','comma':',','colon':':','character':''}[remove[1].lower()]):
        return value[:-1] or None


def quantities(text, previous):
    text = _FORMAT.sub('',text).lower()
    if re.search(r'[-+/%$=]|\d[.,]\d|\b(?:not|never|before|instead|except|twice|half|average|percent|ratio|per)\b',text):
        return None
    statement, sep, question = text.partition('how many ')
    if not sep or _NUMBER.search(question) or not question.endswith('?'):
        return None
    question=question[:-1].strip()
    if not question or not statement.strip():
        return None
    numbers = list(_NUMBER.finditer(statement))
    def number(m):
        return int(m[0]) if m[0].isdigit() else _WORDS.index(m[0])
    if len(numbers)==2:
        a,b=numbers
        x,y=map(number,numbers)
        middle=statement[a.end():b.start()].strip()
        after=statement[b.end():].strip(' .,')
        groups=re.fullmatch(r'(\w+) (?:of|with|containing)',middle)
        unit=re.fullmatch(r'(\w+) each',after)
        if groups and unit and question in (unit[1],unit[1]+' in total',unit[1]+' is that',unit[1]+' altogether'):
            return x*y,groups[1],y,unit[1]
        if re.fullmatch(r'\w+[.,]?(?: (?:at|on|during|after) (?:the )?\w+)?',middle) and re.fullmatch(r'(?:leave|depart|exit|are removed|are sold|are lost)',after) and re.match(r'(?:remain|are left|are there now)\b',question):
            if x>=y and not re.search(r'\b(?:each|more|another)\b',middle):
                return x-y,None,None,middle.split()[0].rstrip('.,') if middle else None
    if len(numbers)!=1 or not previous:
        return None
    if _NUMBER.search(previous) is None or re.search(r'\b(?:unrelated|different|new topic|ignore|hypothetical)\b',statement):
        return None
    initial=quantities(previous,None)
    if not initial:
        return None
    total,group,size,unit=initial
    delta=number(numbers[0])
    tail=statement[numbers[0].end():].strip(' .,')
    change=re.fullmatch(r'(more|additional|fewer|less) (\w+)',tail)
    if (change and unit and question in (unit,unit+' in total',unit+' now',unit+' remain')
            and change[2] in (unit,group)):
        scale=size if change[2]==group else 1
        updated=total+delta*scale*(-1 if change[1] in ('fewer','less') else 1)
        if updated>=0:
            return updated,None,None,unit
    inverse={'empty':'occupied','available':'unavailable','open':'closed','full':'vacant',
             'used':'unused','sold':'unsold','complete':'incomplete','active':'inactive'}
    inverse.update({v:k for k,v in inverse.items() if v not in inverse})
    state=re.fullmatch(r'(\w+) are (\w+)',tail)
    if state and state[1]==unit and state[2] in inverse and question=='are '+inverse[state[2]] and delta<=total:
        return total-delta,None,None,unit
    if unit and not group and re.fullmatch(r'(?:more )?(?:board|join|arrive|enter)(?: there)?',tail) and re.match(r'are (?:aboard|there|present|on board|inside)',question):
        return total+delta,None,None,unit


def verify(text,recent):
    if len(text)>600 or not _FORMAT.search(text):
        return None
    prior=(recent or {}).get('user') or ''
    if not isinstance(prior,str) or len(prior)>600:
        return None
    if 'how many ' in text.lower():
        result=quantities(text,prior)
        if result:
            return str(result[0])
    else:
        # Only carry forward an independently reproducible edit.
        return edit(text,edit(prior,None))


def literal_repr(text):
    """Render only bounded, literal Python data. No calls or namespace resolution."""
    import ast
    m=re.fullmatch(r"(?i)what is (?:the )?(?:python )?repr of " + chr(96) + r"(.{1,240})" + chr(96) + r"\?",text)
    if not m:
        return None
    try:
        tree=ast.parse(m[1],mode='eval')
        if sum(1 for _ in ast.walk(tree))>64:
            return None
        if any(type(n) not in (ast.Expression,ast.List,ast.Tuple,ast.Dict,ast.Load,ast.Constant,ast.UnaryOp,ast.USub,ast.UAdd) for n in ast.walk(tree)):
            return None
        return repr(ast.literal_eval(tree))
    except (TypeError,ValueError,SyntaxError,RecursionError,OverflowError):
        return None


def transform(text, previous=None):
    """Apply a single position-based operation to an explicit string."""
    match=re.fullmatch(r"(?i)(?:what is )?(?:just )?the result of (.+?) (?:(?:of|from|to|in) )?(?:'([^']+)'|that result)\?",text)
    if not match:
        return None
    action=match[1]
    if not previous and not match[2]:
        return None
    value=match[2] or previous
    if not value or not value.isascii() or len(value)>160:
        return None
    if action.lower()=='reversing':
        return value[::-1]
    change=re.fullmatch(r"(?i)(appending|prepending) '([^']+)'",action)
    if change:
        return value+change[2] if change[1].lower()=='appending' else change[2]+value
    drop=re.fullmatch(r'(?i)(?:deleting|removing) the (first|last) (letter|character)',action)
    if drop and (drop[2].lower()=='character' or value.isalpha()):
        return value[1:] if drop[1].lower()=='first' else value[:-1]
    swap=re.fullmatch(r'(?i)swapping the (first|last) (?:two|2) (letters|characters)',action)
    if swap and len(value)>=2 and (swap[2].lower()=='characters' or value.isalpha()):
        return value[:2][::-1]+value[2:] if swap[1].lower()=='first' else value[:-2]+value[-2:][::-1]
    insert=re.fullmatch(r"(?i)inserting '([^']+)' (before|after) the (first|last) (letter|character)",action)
    if insert and (insert[4].lower()=='character' or value.isalpha()):
        index=(0 if insert[3].lower()=='first' else len(value)-1)+int(insert[2].lower()=='after')
        return value[:index]+insert[1]+value[index:]


def exact_task(prompt,recent):
    if len(prompt)>400:
        return None
    prior=(recent or {}).get('user') or ''
    if not isinstance(prior,str) or len(prior)>400:
        prior=''
    return literal_repr(prompt) or transform(prompt,transform(prior)) or arithmetic(prompt,arithmetic(prior))


def arithmetic(text,previous=None):
    """One explicit operation. Recompute a referenced prior result from source."""
    from fractions import Fraction
    m=re.fullmatch(r'(?i)what is (-?[0-9]{1,9}|that result) (.+)\?',text)
    if not m or (m[1].lower()=='that result' and previous is None):
        return None
    x=Fraction(previous if m[1].lower()=='that result' else m[1])
    action=m[2].lower()
    scale={'doubled':2,'tripled':3,'quadrupled':4,'halved':Fraction(1,2)}
    if action in scale:
        value=x*scale[action]
    else:
        op=re.fullmatch(r'(increased by|decreased by|plus|minus|times|multiplied by|divided by) (-?[0-9]{1,9})',action)
        if not op:
            return None
        y=int(op[2])
        if op[1]=='divided by':
            if y==0:
                return None
            value=x/y
        elif op[1] in ('times','multiplied by'):
            value=x*y
        elif op[1] in ('plus','increased by'):
            value=x+y
        else:
            value=x-y
    return str(value) if value.denominator==1 else None
