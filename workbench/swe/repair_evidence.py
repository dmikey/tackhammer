from math import isfinite


def rank_evidence(candidates, similarities):
    """Return up to two non-overlapping locations with inclusive line bounds."""
    evidence = {}
    for (location, lexical, grounded), cosine in zip(candidates, similarities):
        path, start, end = location
        if not path or start < 1 or end < start:
            continue
        if not isfinite(lexical) or not isfinite(cosine) or not -1.0 <= cosine <= 1.0:
            continue
        if cosine < (0.20 if grounded else 0.50):
            continue

        # Merge exact duplicates before ranking so they cannot consume rank slots.
        key = (path, start, end)
        if key in evidence:
            old_lexical, old_cosine, old_grounded = evidence[key]
            lexical = max(lexical, old_lexical)
            cosine = max(cosine, old_cosine)
            grounded = grounded or old_grounded
        evidence[key] = (lexical, cosine, grounded)

    def ranks(column):
        ordered = sorted(evidence, key=lambda loc: (-evidence[loc][column], loc))
        result = {}
        previous = None
        for position, loc in enumerate(ordered, 1):
            value = evidence[loc][column]
            if value != previous:
                rank = position
            result[loc] = rank
            previous = value
        return result

    lexical_rank = ranks(0)
    cosine_rank = ranks(1)
    top_half = (len(evidence) + 1) // 2
    ranked = []
    for loc, (_, _, grounded) in evidence.items():
        lr, cr = lexical_rank[loc], cosine_rank[loc]
        # Lexical scores may use different scales; use ranks, not raw magnitudes.
        if not grounded and (lr > top_half or cr > top_half):
            continue
        score = 1 / (10 + lr) + 1 / (10 + cr)
        if not grounded:
            score *= 0.85
        ranked.append((-score, not grounded, loc))

    selected = []
    for _, _, (path, start, end) in sorted(ranked):
        if any(path == p and start <= hi and lo <= end for p, lo, hi in selected):
            continue
        selected.append((path, start, end))
        if len(selected) == 2:
            break
    return selected


def retrieve(root, issue, target, diagnostic='', shortlist=None, encoder=None):
    """Provide at most two read-only excerpts. Never widen the editable region."""
    import re
    from focus import functions, prior
    from repair_budget import strength
    from heapq import nlargest
    query=issue[:600]+' '+diagnostic[:240]
    if encoder is None:
        from vectors import encoder as load
        encoder=load()
    if encoder is None:
        return []
    if shortlist is None:
        def scored():
            for loc,features in functions(root,query):
                yield (loc,prior(features),strength(features)==2)
        shortlist=nlargest(12,scored(),key=lambda v:v[1])
    candidates=[]
    texts=[]
    path,start,end=target
    for (file,a,b),score,strong in shortlist[:12]:
        if file==path and a<=end and start<=b:
            continue
        f=root/file
        if (not f.is_relative_to(root) or f.resolve()!=f or f.suffix!='.py'
                or not f.is_file() or f.stat().st_size>1500000 or not 1<=a<=b):
            continue
        lines=f.read_text(errors='replace').splitlines()
        excerpt='\n'.join(lines[a-1:min(b,a+11)])[:520]
        if not excerpt.strip():
            continue
        signature=excerpt.splitlines()[0]
        symbol=re.search(r'\b(?:def|class)\s+(\w+)',signature)
        exact=bool(symbol and re.search(r'\b'+re.escape(symbol[1])+r'\s*\(',diagnostic))
        candidates.append(((file,a,b),score+80*exact,strong or exact))
        texts.append(file+':'+str(a)+'\n'+excerpt)
    if not texts:
        return []
    vectors=encoder.encode([query]+texts)
    selected=rank_evidence(candidates,vectors[1:]@vectors[0])
    lookup={loc:text for (loc,_,_),text in zip(candidates,texts)}
    return [(loc,lookup[loc]) for loc in selected]
def package_anchor(root,issue):
    """Recover weak locations from an explicitly named module and literal example."""
    import ast
    import re
    text=issue[:4000]
    terms=set(re.findall('[a-z]{4,}',text.partition('\n')[0].lower()))
    modules=list(dict.fromkeys(re.findall(r'(?<![\w.])([a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*){2,5})\b',text)))[:6]
    if not modules or not terms:
        return
    root=root.resolve()
    matches=set()
    budget=1_000_000
    for module in modules:
        folder=root.joinpath(*module.split('.'))
        if folder.resolve()!=folder or not folder.is_dir():
            continue
        from itertools import islice
        files=list(islice(folder.glob('*.py'),25))
        if len(files)>24:
            continue
        for path in sorted(files):
            if path.is_symlink() or not path.is_file() or path.stat().st_size>min(160000,budget):
                continue
            budget-=path.stat().st_size
            try:
                tree=ast.parse(path.read_text())
            except (OSError,ValueError,SyntaxError,RecursionError):
                continue
            for node in ast.walk(tree):
                if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    continue
                if not terms.intersection(t.rstrip('s') for t in node.name.lower().split('_')):
                    continue
                for val in ast.walk(node):
                    if not isinstance(val,ast.Constant) or type(val.value)!=str:
                        continue
                    literal=val.value.strip()
                    if 5<=len(literal)<=90 and literal in text and any(c in literal for c in '.:()[]<>'):
                        matches.add((str(path.relative_to(root)),max(node.lineno,val.lineno-5),min(node.end_lineno,val.lineno+5)))
    if len(matches)==1:
        return matches.pop()


def declaration_anchor(root, issue):
    """Prefer an option declaration or a config consumer with matching API evidence."""
    import ast
    import re
    title=issue.partition('\n')[0]
    flags=set(re.findall(r'(?<![\w-])--[a-zA-Z][\w-]+',title))
    settings=set(re.findall(r'(?m)^\s*([a-z]\w*_\w+)\s*=',issue[:4000]))
    settings={s for s in settings if re.search(r'\b'+re.escape(s)+r'\b',title)}
    if len(flags|settings)!=1:return
    key=next(iter(flags|settings))
    symbols=set(re.findall(r'(?m)^\s*@(\w{4,})\b',issue[:4000]))
    if settings and not symbols:return
    matches=set()
    root=root.resolve()
    for path in root.rglob('*.py'):
        rel=path.relative_to(root)
        if any(part.startswith(('.', 'test_')) or part in ('tests','test','vendor','build') for part in rel.parts):continue
        try:
            if path.resolve()!=path or path.stat().st_size>800000:continue
            source=path.read_text()
            if key not in source:continue
            tree=ast.parse(source)
        except (OSError,SyntaxError,UnicodeError,RecursionError,ValueError):
            continue
        for node in ast.walk(tree):
            if flags:
                if not isinstance(node,ast.Call) or getattr(node.func,'attr','') not in ('addoption','add_option','add_argument','option'):continue
                if not any(isinstance(a,ast.Constant) and a.value==key for a in node.args):continue
                matches.add((str(rel),node.lineno,node.end_lineno))
            elif isinstance(node,ast.ClassDef):
                # Options can be handled in a sibling method while a special
                # branch bypasses that method. Match the reported API scope.
                if not any(isinstance(n,ast.Attribute) and n.attr==key for n in ast.walk(node)):continue
                for func in node.body:
                    if not isinstance(func,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
                    for loop in ast.walk(func):
                        if not isinstance(loop,ast.For):continue
                        if not any(isinstance(n,ast.Attribute) and n.attr.rstrip('s') in symbols
                                   for n in ast.walk(loop.iter)):continue
                        matches.add((str(rel),max(func.lineno,loop.lineno-3),min(func.end_lineno,loop.lineno+8),node.name))
    if settings and len(matches)>1:
        if re.search(r'(?m)^def \w+\(',issue) and not re.search(r'(?m)^class |def \w+\((self|cls)\b',issue):
            matches={m for m in matches if 'function' in m[3].lower()}
    if len(matches)==1:return matches.pop()[:3]


def setting_example(source,issue,start):
    """Nearest earlier use of a reported setting, outside the numbered viewport."""
    import re
    keys=set(re.findall(r'(?m)^\s*([a-z]\w*_\w+)\s*=',issue[:4000]))
    lines=source.splitlines()
    for i in range(start-12,max(-1,start-140),-1):
        if lines[i].startswith('class '):break
        if any(re.search(r'\.'+re.escape(key)+r'\b',lines[i]) for key in keys):
            return '\n'.join(lines[i:i+5])[:410]
    return ''
