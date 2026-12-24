"""Trace one local call edge without running the checkout or the bug report."""
import ast
from collections import Counter
import re


def direct(node):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Name):
        return node.func.id


def params(node):
    return [arg.arg for arg in node.args.posonlyargs+node.args.args+node.args.kwonlyargs]


def infer(source, issue):
    tree=ast.parse(source)
    defs=[n for n in tree.body if isinstance(n,ast.FunctionDef)]
    counts=Counter(n.name for n in defs)
    unique={n.name:n for n in defs if counts[n.name]==1 and not n.decorator_list}
    words=set(re.findall(r'[A-Za-z_]\w*',issue))
    candidates=set()
    raised=set()
    calls=[]
    for name,fn in unique.items():
        nodes=list(ast.walk(fn))
        if any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)) and n is not fn for n in nodes):
            continue
        for node in nodes:
            if isinstance(node,ast.Raise) and isinstance(node.exc,ast.Call) and node.exc.args:
                arg=node.exc.args[0]
                if isinstance(arg,ast.Constant) and isinstance(arg.value,str) and 12<=len(arg.value)<=250 and arg.value in issue:
                    raised.add(name)
            callee=direct(node)
            if callee not in unique or name==callee:
                continue
            calls.append((name,callee,node))
            if not {name,callee}<=words or any(k.arg is None for k in node.keywords) or any(isinstance(a,ast.Starred) for a in node.args):
                continue
            helper=unique[callee]
            supplied={kw.arg for kw in node.keywords}
            supplied.update(a.arg for a in (helper.args.posonlyargs+helper.args.args)[:len(node.args)])
            unused=set(params(fn))- {n.id for n in nodes if isinstance(n,ast.Name)}
            missing=(unused & words & set(params(helper)))-supplied
            if len(missing)==1:
                candidates.add((name,'unused option',callee))
    if len(raised)==1:
        guard=next(iter(raised))
        origins=set()
        edges=[(caller,node) for caller,callee,node in calls if callee==guard]
        if len(edges)==1:
            caller,call=edges[0]
            for value in [*call.args,*(k.value for k in call.keywords)]:
                fn=unique[caller]
                if isinstance(value,ast.Name):
                    assignments=[stmt.value for stmt in fn.body if isinstance(stmt,ast.Assign) and
                                 stmt.lineno<call.lineno and len(stmt.targets)==1 and
                                 isinstance(stmt.targets[0],ast.Name) and stmt.targets[0].id==value.id]
                    stores=[n for n in ast.walk(fn) if isinstance(n,ast.Name) and n.id==value.id and isinstance(n.ctx,ast.Store)]
                    if len(assignments)==len(stores)==1:
                        value=assignments[0]
                producer=direct(value)
                if producer in unique and producer!=guard:
                    origins.add(producer)
                elif isinstance(value,(ast.Call,ast.BinOp,ast.Subscript,ast.IfExp)):
                    origins.add(caller)
        if len(origins)==1:
            candidates.add((next(iter(origins)),'validator input',guard))
        elif not origins and len(edges)==1 and all(isinstance(a,ast.Name) for a in edges[0][1].args):
            candidates.add((guard,'diagnostic',edges[0][0]))
    if len(candidates)==1:
        name,kind,peer=candidates.pop()
        fn=unique[name]
        return fn.lineno,fn.end_lineno,kind,peer


def refine(root, issue, location, evidence):
    if not location:
        return location
    path,start,end=location
    root=root.resolve()
    file=root/path
    try:
        if not path.endswith('.py') or not file.resolve().is_relative_to(root) or file.resolve()!=file.absolute() or file.stat().st_size>500000:
            return location
        result=infer(file.read_text(encoding='utf8'),issue[:12000])
    except (OSError,ValueError,RecursionError,SyntaxError):
        return location
    if not result:
        return location
    lo,hi,reason,peer=result
    evidence['flow_anchor']=[lo,hi,reason,peer]
    if (lo,hi)!=(start,end):
        evidence['previous_location']=location
        for key in ('symbol','declaration','alternate','module_literal'):
            evidence.pop(key,None)
    return path,lo,hi
