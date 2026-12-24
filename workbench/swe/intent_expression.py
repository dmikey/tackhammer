"""Expression-only repair experiment. Never execute source or generated text."""
import ast
import random
from collections import defaultdict


def variables(tree):
    funcs={n.func for n in ast.walk(tree) if isinstance(n,ast.Call)}
    return [n for n in ast.walk(tree) if isinstance(n,ast.Name) and n not in funcs]


def rename(text, mapping):
    tree=ast.parse(text.strip(),mode='eval')
    refs=variables(tree)
    if {v.id for v in refs}!=set(mapping):
        raise ValueError('Changed inputs')
    for v in refs:
        v.id=mapping[v.id]
    return ast.unparse(tree)


def prepare(prompt):
    lead,tail=prompt.split('\nOriginal: ',1)
    original=tail.splitlines()[0]
    goal,sep,bindings=lead.split('Goal: ',1)[1].partition('\nBindings: ')
    if not goal.strip() or '\n' in goal:
        raise ValueError('Missing goal')
    if sep:
        items=[s.strip().split('=') for s in bindings.split(',')]
        if any(len(i)!=2 or not all(v.isidentifier() for v in i) for i in items):
            raise ValueError('Invalid binding')
        mapping=dict(items)
        if len(mapping)!=len(items) or len(set(mapping.values()))!=len(items):
            raise ValueError('Ambiguous binding')
    else:
        names={v.id for v in variables(ast.parse(original,mode='eval'))}
        if len(names)!=1:raise ValueError('Ambiguous input')
        mapping={'input':names.pop()}
    return 'Return one Python expression using '+', '.join(mapping)+'. Goal: '+goal,mapping,original


def restore(text,mapping,original):
    text=text.strip()
    if text.startswith(('```python\n','```\n')) and text.endswith('\n```'):
        text='\n'.join(text.splitlines()[1:-1])
    elif text.startswith('`') and text.endswith('`') and text.count('`')==2:
        text=text[1:-1]
    candidate=rename(text,mapping)
    return 'SKIP' if candidate==ast.unparse(ast.parse(original,mode='eval')) else candidate


def corpus(rows, seed):
    labels=defaultdict(set)
    for row in rows:
        prompt,answer=(m['content'] for m in row['messages'])
        try:
            question,mapping,original=prepare(prompt)
            value=rename(original if answer=='SKIP' else answer,{v:k for k,v in mapping.items()})
        except (SyntaxError,ValueError,IndexError):
            continue
        labels[question].add(value)
    groups=defaultdict(list)
    for q,values in labels.items():
        if len(values)==1:
            groups[next(iter(values))].append(q)
    rng=random.Random(seed)
    for queries in groups.values():rng.shuffle(queries)
    while groups:
        keys=sorted(groups)
        rng.shuffle(keys)
        for answer in keys:
            q=groups[answer].pop()
            yield dict(messages=[dict(role='user',content=q),dict(role='assistant',content=answer)])
            if not groups[answer]:del groups[answer]
