"""Constrained Python repair proposals from issue, source and a previous diff."""
import ast
from collections import Counter
import difflib
import re
import subprocess
from recovery import validate_change

def classify(report,adapter):
    import engine
    if isinstance(adapter,tuple):
        from clean_context import select_adapter
        adapter=select_adapter(report[:500],*adapter)
    from run import generate
    model,tok=engine.resident(True)
    try:
        engine.active_bank.select(adapter)
        from pathlib import Path
        head=Path(adapter)/'repair_head.npz'
        if head.is_file():
            from residual_head import predict
            from observation_gate import apply
            return apply(predict(model,tok,report,head),report,head.parent)
        prediction=generate(model,tok,'Next repair: '+report[:500],'stream',8,stop_line=True)
        return engine.decoded(tok.decode(prediction['ids'])).strip().lower()
    finally:
        engine.active_bank.select()
        engine.active_adapter=None

def options(source,issue,removed,added):
    from peer_conversion import alternatives
    yield from alternatives(source,issue,removed,added)
    from repair_contract import metadata_repairs
    from repair_boundary import transitions
    yield from transitions(source,issue)
    yield from metadata_repairs(source,issue)
    tree=ast.parse(source)
    lines=source.splitlines(True)
    words=set(re.findall(r'\b\w+\b',issue))
    classes=[n for n in tree.body if isinstance(n,ast.ClassDef)]
    owners=[c for c in classes if c.name in words]
    hits=[[n.lineno for n in c.body if isinstance(n,ast.Assign)
           and lines[n.lineno-1].rstrip()==removed] for c in owners]
    if len(owners)>=2 and all(len(h)==1 for h in hits) and added.partition('=')[0]==removed.partition('=')[0]:
        yield 'siblings',f'Only one of {len(owners)} named classes changed. Peers have the identical declaration {removed.strip()}.', ''.join(
            added+'\n' if [i] in hits else line for i,line in enumerate(lines,1))
    for cls in classes:
        funcs={f.name:f for f in cls.body if isinstance(f,ast.FunctionDef)}
        if cls.name in words:
            # Infer missing protocol methods only for a unique delegate.
            get=funcs.get('__getitem__')
            if get and '__len__' in words and '__len__' not in funcs and len(get.args.args)==2:
                obj,index=[a.arg for a in get.args.args]
                fields={n.value.attr for n in ast.walk(get) if isinstance(n,ast.Subscript)
                        and isinstance(n.slice,ast.Name) and n.slice.id==index
                        and isinstance(n.value,ast.Attribute) and isinstance(n.value.value,ast.Name)
                        and n.value.value.id==obj}
                # Prefer the path handling sequence slices over exception fallbacks.
                if len(fields)>1:
                    sliced={n.value.attr for branch in ast.walk(get) if isinstance(branch,ast.If)
                            and isinstance(branch.test,ast.Call) and isinstance(branch.test.func,ast.Name)
                            and branch.test.func.id=='isinstance' and len(branch.test.args)==2
                            and ast.unparse(branch.test.args[0])==index and ast.unparse(branch.test.args[1])=='slice'
                            for stmt in branch.body for n in ast.walk(stmt) if isinstance(n,ast.Subscript)
                            and isinstance(n.value,ast.Attribute) and ast.unparse(n.slice)==index
                            and ast.unparse(n.value.value)==obj}
                    if len(sliced)==1:fields=sliced
                if len(fields)==1:
                    field=fields.pop()
                    pad=' '*get.col_offset
                    insertion=f'\n{pad}def __len__({obj}):\n{pad}    return len({obj}.{field})\n'
                    yield 'protocol',f'{cls.name} supports indexing via {obj}.{field} but lacks __len__ for sequence consumers.', ''.join(lines[:get.end_lineno]+[insertion]+lines[get.end_lineno:])
            # Reuse a helper already applied to similar attributes.
            helpers={n.func.id for n in ast.walk(tree) if isinstance(n,ast.Call)
                     and isinstance(n.func,ast.Name) and n.func.id in words
                     and len(n.args)==1 and isinstance(n.args[0],ast.Attribute)}
            title=set(re.findall(r'\b\w+\b',issue.splitlines()[0]))
            helpers &= title
            for f in funcs.values():
                for node in ast.walk(f):
                    if not isinstance(node,ast.Tuple):continue
                    for elt in node.elts:
                        if not isinstance(elt,ast.Attribute) or elt.attr not in title:continue
                        text=ast.get_source_segment(source,elt)
                        line=lines[elt.lineno-1]
                        if line.strip()!=text+',':continue
                        for helper in sorted(helpers):
                            yield 'callee',f'Caller uses the returned tuple unchanged. Its producer omits {helper} on {text} while a peer uses it.',''.join(lines[:elt.lineno-1]+[
                                line.replace(text,f'{helper}({text})')]+lines[elt.lineno:])
        # Infer precondition conventions from sibling methods.
        patterns=Counter()
        for name,f in funcs.items():
            for stmt in f.body:
                if not isinstance(stmt,ast.Expr) or not isinstance(stmt.value,ast.Call):continue
                call=stmt.value
                if (isinstance(call.func,ast.Attribute) and isinstance(call.func.value,ast.Name)
                    and call.func.value.id=='self' and call.func.attr in funcs and len(call.args)==1
                    and not call.keywords and isinstance(call.args[0],ast.Constant) and call.args[0].value==name
                    and any(isinstance(x,ast.Raise) for x in ast.walk(funcs[call.func.attr]))):
                    patterns[call.func.attr]+=1
        for helper,count in patterns.items():
            if count<2 or not re.search(r'\b(raise|reject|disallow|unsupported)\w*',issue,re.I):continue
            for name,f in funcs.items():
                if name not in re.findall(r'\b(\w+)\s*\(',issue.splitlines()[0]):continue
                if any(isinstance(x,ast.Attribute) and x.attr==helper for x in ast.walk(f)):continue
                body=f.body[int(ast.get_docstring(f) is not None):]
                if not body or body[0].lineno==f.lineno:continue
                idx=body[0].lineno-1
                insert=' '*body[0].col_offset+f'self.{helper}({name!r})\n'
                yield 'guard',f'{count} peers call {helper} to reject unsupported inputs. {name} is missing this check.',''.join(lines[:idx]+[insert]+lines[idx:])
    if removed.strip().startswith('if ') and added.strip().startswith('if '):
        try:expr=ast.parse(added.strip()+' pass').body[0].test
        except SyntaxError:return
        if isinstance(expr,ast.BoolOp) and isinstance(expr.op,ast.Or) and len(expr.values)==2:
            a,b=expr.values
            if (isinstance(b,ast.BoolOp) and isinstance(b.op,ast.And) and len(b.values)==2
                and isinstance(b.values[0],ast.Call) and isinstance(b.values[0].func,ast.Name)
                and b.values[0].func.id=='isinstance' and ast.dump(a)==ast.dump(b.values[1])
                and isinstance(a,ast.Compare) and b.values[0].args
                and ast.dump(a.left)==ast.dump(b.values[0].args[0])):
                indices=[i for i,line in enumerate(lines) if line.rstrip()==removed]
                if len(indices)==1:
                    idx=indices[0]
                    pad=removed[:len(removed)-len(removed.lstrip())]
                    line=pad+'if '+ast.unparse(b)+':\n'
                    # Preserve validation of a documented singleton sentinel before array conversion.
                    var=ast.unparse(a.left)
                    check=b.values[0]
                    if (len(check.args)==2 and ast.unparse(check.args[1])=='str'
                            and len(a.ops)==1 and isinstance(a.ops[0],ast.Eq)
                            and isinstance(a.comparators[0],ast.Constant)
                            and isinstance(a.comparators[0].value,str)
                            and re.search(r'(?m)^\s*'+re.escape(var)+r'\s*:[^\n]*'+re.escape(a.comparators[0].value),source)
                            and re.search(r'\b(?:asarray|array)\('+re.escape(var)+r'\)', ''.join(lines[idx+1:idx+14]))):
                        line=(pad+'if '+ast.unparse(check)+':\n'+pad+'    if '+var+' != '+ast.unparse(a.comparators[0])+':\n'
                              +pad+'        raise ValueError("Invalid '+var+' value")\n')
                    yield 'guard','The comparison runs before isinstance. Other types can raise before the check is reached.',''.join(lines[:idx]+[line]+lines[idx+1:])

def propose(root,issue,patch,adapter):
    paths=re.findall(r'^\+\+\+ b/(.+\.py)$',patch,re.M)
    if len(paths)!=1:return '',{}
    path=paths[0]
    file=root/path
    if not file.is_relative_to(root) or file.resolve()!=file or not file.is_file():return '',{}
    source=file.read_text()
    minus=[l[1:] for l in patch.splitlines() if l.startswith('-') and not l.startswith('---')]
    plus=[l[1:] for l in patch.splitlines() if l.startswith('+') and not l.startswith('+++')]
    if len(minus)!=1 or len(plus)!=1:return '',{}
    try:candidates=list(options(source,issue,minus[0],plus[0]))
    except SyntaxError:return '',{}
    if not candidates:
        from trace_repair import retry
        traced=retry(root,file,source,issue,plus[0],adapter)
        if traced:return traced
        from feedback_anchor import alternate
        return alternate(root,issue,plus[0],adapter)
    evidence='; '.join(c[1] for c in candidates)
    q=f'Issue: {issue[:185]}\nAttempt: {plus[0][:100]}\nEvidence: {evidence[:160]}'
    from clean_context import compact
    label=classify(compact(q),adapter)
    meta=dict(advice=label,options=[c[0] for c in candidates])
    if label=='abstain':return '',meta
    preferred=[c for c in candidates if c[0]==label] or candidates
    if len(preferred)!=1:return '',meta
    kind,_,new=preferred[0]
    validate_change(source,new)
    diff=''.join(difflib.unified_diff(source.splitlines(True),new.splitlines(True),'a/'+path,'b/'+path))
    subprocess.run(['/usr/bin/git','apply','--check','-'],cwd=root,text=True,input=diff,check=True,timeout=10)
    return diff,dict(meta,chosen=kind)
