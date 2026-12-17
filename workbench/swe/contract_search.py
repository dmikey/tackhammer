"""Find API contracts outside an unsuccessful edit, without loading project code."""
import ast
import json
import re
from pathlib import Path
from focus import sources
from locate import source_candidates, score

def boundaries(text, tree, names):
    lines=text.splitlines(True)
    # A word boundary cannot match between punctuation and whitespace.
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef):
            continue
        code = ''.join(lines[fn.lineno-1:fn.end_lineno])
        if 're.escape(' not in code or 're.compile(' not in code:
            continue
        for name in names:
            if not name.isidentifier() or not re.search(r'\b'+name+r'\s*=.*re\.escape\(',code):
                continue
            edited=lines.copy()
            changed=[]
            for n in ast.walk(fn):
                if not isinstance(n,ast.JoinedStr) or n.lineno!=n.end_lineno:
                    continue
                line=lines[n.lineno-1]
                if '{'+name+'}' in line and line.rstrip().endswith((')\\b"',")\\b'")):
                    edited[n.lineno-1]=line.replace(r')\b',r')(?!\w)')
                    changed.append(n.lineno)
            if changed:
                yield min(changed),'guard',f'The escaped {name} pattern requires a word transition after a nonword token. Reject a following word character instead.', ''.join(edited)

def multiple(text,tree,names):
    funcs={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
    for key in names:
        fn=funcs.get(key+'_option')
        if not fn or len(fn.args.args)!=1 or 'Set[str]' not in ast.unparse(fn.returns or ast.Constant(None)):
            continue
        arg=fn.args.args[0].arg
        templates={ast.unparse(n.value) for f in funcs.values() for n in ast.walk(f)
                   if isinstance(n,ast.Return) and isinstance(n.value,ast.SetComp)
                   and arg+".split(',')" in ast.unparse(n.value) and '.strip()' in ast.unparse(n.value)}
        returns=[n for n in ast.walk(fn) if isinstance(n,ast.Return)]
        if len(templates)!=1 or len(returns)!=2 or not all(n.value for n in returns):
            continue
        lines=text.splitlines(True)
        updates=0
        for n in returns:
            value=ast.unparse(n.value)
            if value==arg:
                replacement=next(iter(templates))
            elif isinstance(n.value,ast.Constant) and isinstance(n.value.value,str):
                replacement='{'+value+'}'
            else:
                break
            if n.lineno!=n.end_lineno or 'return '+value not in lines[n.lineno-1]:
                break
            lines[n.lineno-1]=lines[n.lineno-1].replace('return '+value,'return '+replacement)
        else:
            for n in ast.walk(tree):
                if (isinstance(n,ast.Compare) and len(n.ops)==1 and isinstance(n.ops[0],ast.Eq)
                        and isinstance(n.comparators[0],ast.Attribute) and n.comparators[0].attr==key
                        and n.lineno==n.end_lineno):
                    target=' == '+ast.unparse(n.comparators[0])
                    if target in lines[n.lineno-1]:
                        lines[n.lineno-1]=lines[n.lineno-1].replace(target,' in '+target[4:])
                        updates+=1
            if updates:
                yield fn.lineno,'siblings',f'{fn.name} promises a set but returns one scalar. Match the adjacent list parser and update equality consumers.', ''.join(lines)

def limits(text,tree,names):
    functions=[(cls.name,f) for cls in tree.body if isinstance(cls,ast.ClassDef)
               for f in cls.body if isinstance(f,ast.FunctionDef) and f.name=='eval' and len(f.args.args)>=2]
    for name,fn in functions:
        if name not in names:
            continue
        arg=fn.args.args[1].arg
        first=fn.body[0]
        if not isinstance(first,ast.If) or arg+'.is_Integer' not in ast.unparse(first.test):
            continue
        peers=[f for other,f in functions if other!=name and f.args.args[1].arg==arg
               and isinstance(f.body[0],ast.If) and ast.unparse(f.body[0].test)==arg+' is S.Infinity'
               and [ast.unparse(s) for s in f.body[0].body]==['return S.Infinity']]
        if len(peers)<2 or 'S.Infinity' in ast.unparse(fn):
            continue
        lines=text.splitlines(True)
        pad=' '*first.col_offset
        optional=fn.args.args[2:]
        if len(optional)!=len(fn.args.defaults) or any(ast.unparse(d)!='None' for d in fn.args.defaults):
            continue
        condition=ast.unparse(peers[0].body[0].test)+''.join(' and '+a.arg+' is None' for a in optional)
        lines.insert(first.lineno-1,f'{pad}if {condition}:\n{pad}    return S.Infinity\n')
        # Polynomial branches consume finite integer indices. Require both
        # an integer conversion here and a peer's validation convention.
        if (optional and arg+'.is_nonnegative' in ast.unparse(first.test)
                and 'int('+arg+')' in ast.unparse(first)
                and any('raise ValueError' in ast.unparse(f) for f in peers)):
            lines.insert(first.lineno, f"{pad}if {arg}.is_Number and not ({ast.unparse(first.test)}):\n{pad}    raise ValueError('A finite nonnegative integer index is required.')\n")
        yield first.lineno,'guard',f'{name}.eval checks integer inputs first. Peer evaluators handle positive infinity before checking integer properties.', ''.join(lines)

def search(root,issue):
    title=issue.splitlines()[0]
    names=set(re.findall(r'\b\w+',title.replace('--','').replace('-','_')))
    rules=[]
    if 'punctuation' in issue.lower():
        rules.append(('re.escape(',boundaries))
    if re.search(r'multiple|more than one|comma.separated',issue,re.I):
        rules.append(('_option(',multiple))
    if re.search(r'\b(?:limit|infinity)\b',issue,re.I) and re.search(r'should (?:be|return) (?:oo|infinity)\b',issue,re.I):
        rules.append(('S.Infinity',limits))
    if not rules:
        return []
    hits=[]
    ranker=json.loads(Path(__file__).with_name('router.json').read_text())
    for path in sources(root):
        text=path.read_text(errors='replace')
        for token,rule in rules:
            if token not in text or '\ufffd' in text or not any(name in text for name in names if len(name)>2):
                continue
            try:
                tree=ast.parse(text)
            except (SyntaxError,ValueError,RecursionError):
                continue
            for line,kind,reason,edit in rule(text,tree,names):
                blocks=source_candidates(issue,[(path.relative_to(root),text.splitlines())])
                rank=max((score(ranker,v) for (_,a,b),v in blocks.items() if a<=line<=b),default=0)
                hits.append((rank,path,kind,reason,edit))
    if not hits:
        return []
    best=max(h[0] for h in hits)
    return [h[1:] for h in hits if h[0]==best]
