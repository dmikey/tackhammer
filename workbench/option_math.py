"""Small, conservative comparison tool for options supplied in the conversation."""
from decimal import Decimal
import re

_ROW = re.compile(
    r'(?:^|[.!?;\n]\s*)([A-Za-z][\w-]*(?: [\w-]+){0,3}?)'
    r'(?: costs?| is|:| for)\s*([$£€])(\d{1,9}(?:\.\d{1,2})?)'
    r'(?:\s+(?:and )?(?:takes?|in|for)|,)\s*(\d{1,6})\s*(minutes?|hours?|days?|weeks?)'
    r'(?=$|[.!?;\n])', re.I)
_UNITS = {'minute':1, 'hour':60, 'day':1440, 'week':10080}
_NUM = dict(zip('one two three four five six seven eight nine ten eleven twelve'.split(),range(1,13)))


def records(text):
    rows = [m.groups() for m in _ROW.finditer(text)]
    if (len(rows)<2 or len(rows)!=len(re.findall(r'[$£€]',text))
            or len({r[0].lower() for r in rows})!=len(rows)
            or len({r[1] for r in rows})!=1):
        return []
    return [(name,currency,Decimal(price),int(n),unit.lower().rstrip('s')) for name,currency,price,n,unit in rows]


def compare(prompt, history):
    if len(prompt)>1800 or prompt.count("?")>1 or not re.search(r'(?i)\b(which|what|who)\b',prompt):
        return None
    if re.search(r'(?i)\b(?:actually|correction|change|changed|now costs?|but|per|budget|plus|additional|more expensive|more than|slower|longer|include|exclude|excluding|except|without|not|instead|discount|tax|fee|fees|if|unless|ignore|before|after|less than|justify|explain|json|translate|poem|rewrite|code|email|exactly|only)\b',prompt):
        return None
    rows=records(prompt)
    if not rows and history and not re.search(r'[$£€]',prompt):
        last=history[-1]
        if (not isinstance(last,dict) or any(last.get(k) for k in ('attachments','source_paths','timer_setup','origin_chat'))
                or last.get('outcome')=='needs-work' or len(str(last.get('user','')))>1800
                or not re.search(r'(?i)\b(one|ones|those|these|them|which of the two|which qualifies)\b',prompt)):
            return None
        rows=records(str(last.get('user','')))
    if not rows:
        return None
    price=re.search(r'(?i)\b(cheaper|cheapest|least expensive|costs? less|lowest price)\b',prompt)
    duration=re.search(r'(?i)\b(faster|fastest|quickest|shortest)\b',prompt)
    limit=re.search(r'(?i)\b(?:deadline (?:is|of)|within|at most|no more than|in under)\s+(\d{1,6}|[a-z]+)[ -](minutes?|hours?|days?|weeks?)\b',prompt)
    if limit:
        if not re.search(r'(?i)\b(qualif\w+|meets?|fits?|arrives?|makes?|options?|delivered)\b',prompt):
            return None
        n,unit=limit.groups()
        n=int(n) if n.isdigit() else _NUM.get(n.lower())
        if n is None or price or duration or 'under' in limit[0].lower():
            return None
        maximum=n*_UNITS[unit.lower().rstrip('s')]
        valid=[r for r in rows if r[3]*_UNITS[r[4]]<=maximum]
        if not valid:
            return 'None of the listed options meet that deadline.'
        return ', '.join(f'{r[0]} ({r[3]} {r[4]}'+('s' if r[3]!=1 else '')+')' for r in valid)+(' meets' if len(valid)==1 else ' meet')+' the deadline.'
    if bool(price)==bool(duration) or re.search(r'(?i)\b(deadline|within|under|budget|limit|at most)\b',prompt):
        return None
    if len(rows)!=2 or (duration and rows[0][4]!=rows[1][4]):
        return None
    index=2 if price else 3
    a,b=sorted(rows,key=lambda r:r[index])
    diff=b[index]-a[index]
    if diff==0:
        return f'{a[0]} and {b[0]} cost the same.' if price else f'{a[0]} and {b[0]} take the same time.'
    if price:
        return f'{a[0]} costs {a[1]}{a[2]}, which is {a[1]}{diff} less than {b[0]} ({b[1]}{b[2]}).'
    return f'{a[0]} is {diff} {a[4]}'+('s' if diff!=1 else '')+f' faster than {b[0]}.'
