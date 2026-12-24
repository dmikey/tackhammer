"""Resolve issue symbols to unique declarations, never to incidental call sites."""
import ast
import os
from pathlib import Path
import re


def exported_site(root,issue):
    """Anchor package API work at a referenced existing export."""
    if not re.search(r'(?i)\b(?:top[ -]?level|public API|package root|re-?export)\b',issue.partition('\n')[0]):
        return
    cited=set(re.findall(r'`([a-zA-Z_]\w*)`',issue[:4000]))
    if not cited:return
    root=Path(root).resolve()
    names=set(re.findall(r'\b[a-zA-Z_]\w*\b',issue[:4000].lower()))
    hits=set()
    for parent in [root,root/'src',root/'lib']:
        if not parent.is_dir() or parent.is_symlink():continue
        for path in parent.glob('*/__init__.py'):
            if path.parent.name.lower() not in names or path.resolve()!=path:continue
            try:
                if not path.is_file() or path.stat().st_size>1_500_000:continue
                tree=ast.parse(path.read_text(encoding='utf8'))
            except (ValueError,RecursionError,SyntaxError,OSError):continue
            for node in tree.body:
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                    if node.name in cited:
                        hits.add((str(path.relative_to(root)),node.lineno,node.end_lineno))
                    if node.name=='__getattr__' and isinstance(node,ast.FunctionDef):
                        # Lazy package exports often have no module-level assignment.
                        for branch in node.body:
                            if isinstance(branch,ast.If) and any(
                                    isinstance(part,ast.Constant) and isinstance(part.value,str)
                                    and part.value in cited for part in ast.walk(branch.test)):
                                hits.add((str(path.relative_to(root)),branch.lineno,branch.body[-1].end_lineno))
                    continue
                for item in ast.walk(node):
                    if ((isinstance(item,ast.Name) and isinstance(item.ctx,ast.Store) and item.id in cited)
                            or (isinstance(item,ast.alias) and (item.asname or item.name) in cited)):
                        hits.add((str(path.relative_to(root)),getattr(item,'lineno',node.lineno),
                                  getattr(item,'end_lineno',node.end_lineno)))
    if len(hits)==1:return hits.pop()
    if hits and len({p for p,_,_ in hits})==1:
        first,last=min(hits),max(hits)
        if last[2]-first[1]<25:return first[0],first[1],last[2]


def declarations(root, issue):
    exported=exported_site(root,issue)
    if exported:return exported
    title = issue.partition('\n')[0][:500]
    settings = set(re.findall(r'\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b', title))
    qualified = set(re.findall(r'\b([A-Z]\w*)\.([a-zA-Z_]\w+)\b', title))
    funcs = set(re.findall(r'\b([a-z]\w*_[a-z]\w*)\b', title))
    config = bool(settings and re.search(r'\bdefaults?\b', title, re.I))
    if config:
        if len(settings)!=1:return
        key = next(iter(settings))
        # Only allow a singular/plural variant explicitly mentioned by the reporter.
        names = {key} | ({key+'S',key.removesuffix('S')} & set(re.findall(r'\b[A-Z][A-Z0-9_]+\b',issue[:4000])))
    elif len(qualified)==1:
        owner,name=next(iter(qualified))
        names={name}
    elif not qualified and len(funcs)==1:
        names=funcs
    else:return reexported_function(root,issue)
    root = Path(root).resolve()
    found=set()
    token=re.compile(r'(?m)^[ \t]*(?:'+('|'.join(map(re.escape,names)) if config else r'(?:async\s+)?def\s+'+'|'.join(map(re.escape,names)))+r')\b')
    for folder,dirs,files in os.walk(root):
        dirs[:]=[d for d in dirs if not d.startswith('.') and d not in {'test','tests','build','vendor','node_modules','examples','docs','dist','venv'}]
        for filename in files:
            if not filename.endswith('.py') or filename.startswith(('test_','.')) or filename.endswith('_test.py'):continue
            path=Path(folder)/filename
            try:
                if path.is_symlink() or path.stat().st_size>1_500_000:continue
                src=path.read_text(encoding='utf8')
                if not token.search(src):continue
                tree=ast.parse(src)
            except (ValueError,RecursionError,SyntaxError,OSError):continue
            for top in tree.body:
                if config:
                    target = (top.targets[0] if isinstance(top,ast.Assign) and len(top.targets)==1
                              else top.target if isinstance(top,ast.AnnAssign) and top.value is not None else None)
                    if isinstance(target,ast.Name) and target.id in names:
                        found.add((str(path.relative_to(root)),top.lineno,top.end_lineno))
                    continue
                if qualified and (not isinstance(top,ast.ClassDef) or top.name!=owner):
                    # Only follow a simple same-module base when the child
                    # doesn't override this method.
                    if not isinstance(top,ast.ClassDef):continue
                    children=[c for c in tree.body if isinstance(c,ast.ClassDef) and c.name==owner]
                    if len(children)!=1 or len(children[0].bases)!=1:continue
                    base=children[0].bases[0]
                    if not isinstance(base,ast.Name) or base.id!=top.name:continue
                    if any(getattr(n,'name',None)==name for n in children[0].body):continue
                for node in top.body if isinstance(top,ast.ClassDef) else [top]:
                    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in names:
                        found.add((str(path.relative_to(root)),node.lineno,node.end_lineno))
                if len(found)>1:return
    if len(found)==1:return found.pop()


def literal_proposal(source, line, issue):
    """Propose an explicit scalar change only for a uniquely resolved declaration."""
    title = issue.partition('\n')[0].strip().removesuffix('.')
    match = re.fullmatch(
        r'(?i:please )?(?i:set|update|change|adjust) (?:(?i:the |default |value |of |for ))*'
        r'`?([A-Z][A-Z0-9_]+)`? (?:(?i:default |value ))*(?i:to|=) `?([^`\n]{1,100})`?',title)
    if not match:return
    key,raw=match.groups()
    try:
        value=ast.parse(raw,mode='eval').body
        if not isinstance(value,ast.Constant) or type(value.value) not in (int,float,bool,str,type(None)):return
        if ast.get_source_segment(raw,value)!=raw:return
        row=source.splitlines(keepends=True)[line-1]
        statement,=ast.parse(row).body
    except (ValueError,IndexError,SyntaxError):return
    if isinstance(statement,ast.Assign) and len(statement.targets)==1:
        target=statement.targets[0]
    elif isinstance(statement,ast.AnnAssign):
        target=statement.target
    else:return
    if not isinstance(target,ast.Name) or not isinstance(statement.value,ast.Constant):return
    if target.id!=key and not (target.id.rstrip('S')==key.rstrip('S') and
            abs(len(target.id)-len(key))==1 and re.search(r'\b'+re.escape(target.id)+r'\b',issue[:4000])):return
    old=statement.value
    if old.value is not None and type(value.value) is not type(old.value):return
    if old.value==value.value:return
    rows=source.splitlines(keepends=True)
    data=row.encode()
    rows[line-1]=(data[:old.col_offset]+raw.encode()+data[old.end_col_offset:]).decode()
    return ''.join(rows)


def _api_names(source):
    tree = ast.parse(source)
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
            if node.name == '__getattr__' and node.args.args:
                param = node.args.args[0].arg
                for branch in ast.walk(node):
                    if not isinstance(branch, ast.If):
                        continue
                    test = branch.test
                    if (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name)
                            and test.left.id == param and isinstance(test.ops[0], (ast.Eq, ast.In))
                            and any(isinstance(n, ast.Return) and n.value for n in branch.body)):
                        names.update(n.value for n in ast.walk(test.comparators[0])
                                     if isinstance(n, ast.Constant) and isinstance(n.value, str))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update(item.asname or item.name.split('.')[0] for item in node.names)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names.update(x.id for target in targets for x in ast.walk(target)
                         if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store))
            if any(isinstance(x, ast.Name) and x.id == '__all__' for x in targets):
                names.update(x.value for x in ast.walk(node.value)
                             if isinstance(x, ast.Constant) and isinstance(x.value, str))
    return {n for n in names if n.isidentifier() and (not n.startswith('_') or n.endswith('__'))}


def api_requirement(path, issue, source):
    """Necessary structural condition for an additive API request, not proof of correctness."""
    title = issue.partition('\n')[0].strip().lower()
    if (Path(path).name != '__init__.py' or not re.match(r'(add|expose|export|re-?export)\b', title)
            or not re.search(r'\b(top[ -]?level|package root|public api)\b', title)
            or re.search(r'\b(docs?|documentation|tests?|warnings?|annotations?|support|examples?)\b', title)):
        return
    before = _api_names(source)
    if not before.intersection(re.findall(r'`([a-zA-Z_]\w*)`',issue[:4000])):
        return

    def check(candidate):
        # A local variable or an unrelated numeric edit cannot add a package API.
        added = _api_names(candidate) - before
        if not any(not name.startswith('_') for name in added):
            raise ValueError('Missing new public export. Define or re-export the requested name at package scope.')
    return check


def preserve_inputs(source, candidate, issue):
    """Reject a direct copy-to-alias substitution followed by a write to a parameter."""
    if '.copy()' not in source or candidate.count('.copy()') >= source.count('.copy()'):
        return
    if re.search(r'(?i)\b(?:in[ -]?place|mutate (?:the )?(?:input|original))\b', issue.splitlines()[0] if issue else ''):
        return
    removed = set(re.findall(r'(?m)^\s*(\w+)\s*=\s*(\w+)\.copy\(\)\s*$',source))
    if not removed:
        return
    tree = ast.parse(candidate)
    for fn in ast.walk(tree):
        if not isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)):
            continue
        params = {a.arg for a in fn.args.posonlyargs+fn.args.args+fn.args.kwonlyargs}
        for block in ast.walk(fn):
            statements = getattr(block, 'body', None)
            if not isinstance(statements, list):
                continue
            for i, stmt in enumerate(statements):
                if not (isinstance(stmt,ast.Assign) and len(stmt.targets)==1 and
                        isinstance(stmt.targets[0],ast.Name) and isinstance(stmt.value,ast.Name)):
                    continue
                name, param = stmt.targets[0].id, stmt.value.id
                if param not in params or (name,param) not in removed:
                    continue
                for later in statements[i+1:]:
                    if any(isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store) and n.id==name
                           for n in ast.walk(later)):
                        break
                    if any(isinstance(n,(ast.Attribute,ast.Subscript)) and isinstance(n.ctx,ast.Store)
                           and isinstance(n.value,ast.Name) and n.value.id==name for n in ast.walk(later)):
                        raise ValueError(f'{name} now aliases caller input {param} before a write. '
                                         'Keep a separate copy and update the state used for the next step.')


def reexported_function(root, issue):
    """Resolve quoted public names through explicit in-tree imports only."""
    cited = set(re.findall(r'`(?:[a-zA-Z_]\w*\.)*([a-zA-Z_]\w*)`', issue[:4000]))
    if not cited or len(cited)>12:
        return
    root = Path(root).resolve()
    hits = set()
    def parse(path):
        if path.resolve()!=path or not path.is_file() or path.stat().st_size>1_500_000:
            return []
        return ast.parse(path.read_text(encoding='utf8')).body
    for parent in [root, root/'src', root/'lib']:
        if parent.is_symlink():
            continue
        for init in parent.glob('*/__init__.py'):
            pkg = init.parent
            if pkg.name in {'test','tests','docs','examples','vendor'}:
                continue
            try:
                for node in parse(init):
                    if not isinstance(node,ast.ImportFrom) or not node.module or node.level>1:
                        continue
                    names = {alias.name for alias in node.names if (alias.asname or alias.name) in cited}
                    if not names:
                        continue
                    parts = node.module.split('.')
                    if not node.level:
                        if parts[0]!=pkg.name:
                            continue
                        parts=parts[1:]
                    if not parts or not all(part.isidentifier() for part in parts):
                        continue
                    path = pkg.joinpath(*parts).with_suffix('.py')
                    for func in parse(path):
                        if isinstance(func,(ast.FunctionDef,ast.AsyncFunctionDef)) and func.name in names:
                            start = func.lineno
                            if ast.get_docstring(func,clean=False) is not None and len(func.body)>1:
                                if func.body[1].lineno-start>16:
                                    start=func.body[1].lineno
                            hits.add((str(path.relative_to(root)),start,func.end_lineno))
            except (SyntaxError, OSError, RecursionError, ValueError, RuntimeError):
                continue
    if len(hits)==1:
        return hits.pop()


def argument_requirement(source, issue):
    """Guard explicit additive function API requests with an unambiguous target."""
    title = issue.partition('\n')[0]
    if (not re.search(r'(?i)\b(?:add|introduce|accept|expose)\b.{0,80}\b(?:parameter|argument|kwarg)\b',title)
            or re.search(r'(?i)\b(?:docs?|examples?|tests?|annotations?|warnings?|not|avoid|instead)\b',title)):
        return None
    names = set(re.findall(r'\b([a-zA-Z_]\w*)\s*\(',title))
    if len(names)!=1:
        return None
    name = names.pop()
    def find(text):
        items = [n for n in ast.walk(ast.parse(text)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))
                 and n.name==name]
        if len(items)==1:
            return items[0]
    def parameters(fn):
        args = fn.args
        return {a.arg for a in args.posonlyargs+args.args+args.kwonlyargs}
    before = find(source)
    if not before or before.args.kwarg:
        return None
    old = parameters(before)
    def compatibility(node):
        args = node.args
        positional = args.posonlyargs+args.args
        defaults = [None]*(len(positional)-len(args.defaults))+args.defaults
        entries = list(zip(positional,defaults))+list(zip(args.kwonlyargs,args.kw_defaults))
        return [a.arg for a in positional],{a.arg:ast.dump(value) if value else None for a,value in entries}
    order, defaults = compatibility(before)
    def check(candidate):
        after = find(candidate)
        if not after or not old.issubset(parameters(after)):
            raise ValueError('Preserve the existing arguments of '+name+'()')
        new_order, new_defaults = compatibility(after)
        if (new_order[:len(order)]!=order or any(new_defaults.get(k)!=v for k,v in defaults.items())
                or any(v is None for k,v in new_defaults.items() if k not in old)):
            raise ValueError('Keep prior positional arguments and defaults, and make the new argument optional')
        added = parameters(after)-old
        if after.args.kwarg:
            added.add(after.args.kwarg.arg)
        used = {n.id for statement in after.body for n in ast.walk(statement)
                if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}
        if not added.intersection(used):
            raise ValueError('Add a caller-controlled argument to '+name+'() and use it in the implementation. A fixed value cannot select behavior.')
    check.target = before
    return check
