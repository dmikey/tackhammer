"""Evidence-based retries for Python overrides, arithmetic and serialization."""
import ast
import difflib
import re
from focus import sources
from recovery import validate_change


def identity(source, issue):
    if '*' not in issue or not re.search(r'\b1\b', issue):
        return
    for cls in ast.parse(source).body:
        if not isinstance(cls,ast.ClassDef):
            continue
        for fn in cls.body:
            if not isinstance(fn,ast.FunctionDef) or fn.name!='__mul__' or len(fn.args.args)!=2:
                continue
            other=fn.args.args[-1].arg
            for i,node in enumerate(fn.body):
                if not isinstance(node,ast.If) or len(node.orelse)!=1 or not i:
                    continue
                branch=node.orelse[0]
                assign=fn.body[i-1]
                if not isinstance(branch,ast.If) or not isinstance(assign,ast.Assign):
                    continue
                if ast.unparse(branch.test)!=f'isinstance({other}, {cls.name})':
                    continue
                if not isinstance(assign.value,ast.BinOp) or not isinstance(assign.value.op,ast.Mult):
                    continue
                name=ast.unparse(assign.targets[0])
                if ast.unparse(node.test)!=f'{name} == 1' or [ast.unparse(x) for x in node.body]!=['return 1']:
                    continue
                last=fn.body[-1]
                if not isinstance(last,ast.Return) or not isinstance(last.value,ast.BinOp):
                    continue
                if not isinstance(last.value.op,ast.Mult) or ast.unparse(last.value.right)!=other:
                    continue
                lines=source.splitlines(True)
                lines[node.lineno-1]=lines[node.lineno-1].replace(ast.unparse(node.test),f'{ast.unparse(branch.test)} and {ast.unparse(node.test)}')
                # Preserve the numeric domain's canonical identity instead of a host integer.
                if not isinstance(assign.targets[0], ast.Name):
                    continue
                ret=node.body[0]
                lines[ret.lineno-1]=lines[ret.lineno-1].replace('return 1','return '+name)
                # Paired operators can share the same literal shortcut.
                for peer in cls.body:
                    if not isinstance(peer,ast.FunctionDef) or peer.name!='__truediv__':
                        continue
                    for before,after in zip(peer.body,peer.body[1:]):
                        if not isinstance(before,ast.Assign) or not isinstance(before.value,ast.BinOp):
                            continue
                        if not isinstance(before.value.op,ast.Div) or not isinstance(after,ast.If):
                            continue
                        if (ast.unparse(before.targets[0])==name and ast.unparse(before.value.left)==ast.unparse(assign.value.left)
                                and ast.unparse(before.value.right)==ast.unparse(assign.value.right)
                                and ast.unparse(after.test)==ast.unparse(node.test)
                                and [ast.unparse(x) for x in after.body]==['return 1']):
                            j=after.body[0].lineno-1
                            lines[j]=lines[j].replace('return 1','return '+name)
                yield 'protocol', 'A numeric identity shortcut bypasses type dispatch and discards a mixed operand. The final branch preserves its type.', ''.join(lines)


def lifecycle(source,issue,root):
    if not re.search(r'pickl|deserializ|round.trip',issue,re.I) or '__getstate__' not in source:
        return
    for attr in set(re.findall(r'\b[a-zA-Z]\w+\b',issue.splitlines()[0].lower())):
        if 'self._'+attr+' =' not in source:
            continue
        original='_original_'+attr
        pattern=re.compile(r'\b(\w+)\.'+original+r'\s*=\s*\1\.'+attr+r'\b')
        for path in sources(root):
            text=path.read_text(errors='replace')
            if not pattern.search(text) or not re.search(r'\*\s*[\w.]+\.'+original+r'\b',text):
                continue
            for fn in ast.walk(ast.parse(source)):
                if not isinstance(fn,ast.FunctionDef) or fn.name!='__getstate__':
                    continue
                if not any(ast.unparse(s)=='state = super().__getstate__()' for s in fn.body):
                    continue
                for stmt in fn.body:
                    if ast.unparse(stmt)!='return state':
                        continue
                    lines=source.splitlines(True)
                    pad=' '*stmt.col_offset
                    # A default object hook can return the live dictionary. A hook
                    # already popping fields relies on a detached mapping.
                    copy = '' if any(ast.unparse(s).startswith('state.pop(') for s in fn.body) else pad+'state = state.copy()\n'
                    lines.insert(stmt.lineno-1,copy+f"{pad}if '{original}' in state:\n{pad}    state['_{attr}'] = state['{original}']\n")
                    yield 'callee',f'Initialization in {path.name} snapshots current {attr} then scales it. Serialization saves the scaled value, so restoring scales twice.', ''.join(lines)
            return


def override(root,issue):
    getters={'get_'+s for s in re.findall(r'\bset_(\w+)\b',issue)}
    if not getters:
        return
    methods={}
    parents={}
    targets=[]
    for path in sources(root):
        text=path.read_text(errors='replace')
        if 'class ' not in text:
            continue
        try: tree=ast.parse(text)
        except SyntaxError:continue
        for c in tree.body:
            if not isinstance(c,ast.ClassDef):continue
            parents.setdefault(c.name,set()).update(ast.unparse(b).split('.')[-1] for b in c.bases)
            named=any(isinstance(a,ast.Assign) and isinstance(a.value,ast.Constant)
                      and isinstance(a.value.value,str) and len(a.value.value)>1
                      and any(isinstance(t,ast.Name) and t.id=='name' for t in a.targets)
                      and re.search(r'\b'+re.escape(a.value.value)+r'\b',issue) for a in c.body)
            for fn in c.body:
                if not isinstance(fn,ast.FunctionDef):continue
                for s in fn.body:
                    if isinstance(s,ast.If) and [ast.unparse(x) for x in s.body]==['return'] and not s.orelse:
                        if any(ast.unparse(s.test)==f'not self.{g}()' for g in getters):
                            methods[c.name,fn.name]=ast.unparse(s.test)
                if named and any(isinstance(s,ast.Expr) and ast.unparse(s).startswith('super().'+fn.name+'(') for s in fn.body[1:]):
                    targets.append((path,c.name,fn))
    for path,cls,fn in targets:
        todo=list(parents[cls])
        seen=set()
        while todo:
            base=todo.pop()
            if base in seen:continue
            seen.add(base)
            todo.extend(parents.get(base,()))
            test=methods.get((base,fn.name))
            if not test or test in ast.unparse(fn):continue
            first=fn.body[1 if ast.get_docstring(fn) is not None else 0]
            lines=path.read_text().splitlines(True)
            pad=' '*first.col_offset
            lines.insert(first.lineno-1,f'{pad}if {test}:\n{pad}    return\n')
            yield path,'guard',f'{cls}.{fn.name} performs side effects before reaching {base}.{fn.name}, which already returns when {test}.',''.join(lines)


def retry(root,path,source,issue,previous,adapter):
    from feedback_repair import classify
    hits=[(path,*h) for rule in (identity(source,issue),lifecycle(source,issue,root)) for h in rule]
    if not hits:
        # Multiple ancestors can independently support the same edit.
        hits=list({(h[0],h[3]):h for h in override(root,issue)}.values())
    if not hits:
        from absence_repair import candidates
        hits=candidates(root,issue)
    from clean_context import compact
    if not hits:
        from contract_search import search
        hits=search(root,issue)
    if not hits:
        from structural_routes import search
        hits=search(root,issue)
    if not hits:
        from contract_extensions import search
        hits=search(root,issue)
    if not hits or len(hits)>4:return
    evidence=' '.join(dict.fromkeys(h[2] for h in hits))
    report=compact(f'Issue: {issue.splitlines()[0]}\nEvidence: {evidence}')
    role=classify(report,adapter)
    meta=dict(advice=role,reason=evidence,options=[h[1] for h in hits],context=report)
    if role=='abstain':return '',meta
    choices=[h for h in hits if h[1]==role] if len(hits)>1 else hits
    if len(choices)!=1:return '',meta
    file,kind,reason,edit=choices[0]
    old=file.read_text()
    validate_change(old,edit)
    rel=str(file.relative_to(root))
    diff=''.join(difflib.unified_diff(old.splitlines(True),edit.splitlines(True),'a/'+rel,'b/'+rel))
    return diff,dict(meta,chosen=kind)
