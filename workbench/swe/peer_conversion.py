"""Recover a conversion contract from an imported helper used by a peer."""
import ast
import re


def assignment(node):
    if not isinstance(node,ast.Assign) or len(node.targets)!=1:return
    target=node.targets[0]
    call=node.value
    if not (isinstance(target,ast.Name) and isinstance(call,ast.Call)
            and isinstance(call.func,ast.Name) and len(call.args)==1 and not call.keywords
            and isinstance(call.args[0],ast.Name) and call.args[0].id==target.id):return
    return target.id,call.func.id


def alternatives(source,issue,removed,added):
    if not re.search(r'\b(?:string\w*|repr\w*|coerc\w*|convert\w*|pars\w*)\b',issue,re.I):return
    tree=ast.parse(source)
    lines=source.splitlines(keepends=True)
    imports=[{alias.name for alias in stmt.names if not alias.asname}
             for stmt in tree.body if isinstance(stmt,ast.ImportFrom)]
    for cls in (n for n in tree.body if isinstance(n,ast.ClassDef)):
        methods=[f for f in cls.body if isinstance(f,ast.FunctionDef)]
        for fn in methods:
            if not re.search(r'(?<!\w)'+re.escape(fn.name)+r'(?!\w)',issue):continue
            params={p.arg for p in fn.args.args[1:]}
            for stmt in ast.walk(fn):
                match=assignment(stmt)
                if not match or lines[stmt.lineno-1].strip()!=removed.strip():continue
                arg,base=match
                if arg not in params or base.startswith('_') or base not in added:continue
                if not any({base,'_'+base}<=group for group in imports):continue
                peers=[p.name for p in methods if p!=fn and arg in {a.arg for a in p.args.args[1:]}
                       and any(assignment(s)==(arg,'_'+base) for s in ast.walk(p))]
                if not peers:continue
                call=stmt.value.func
                line=lines[call.lineno-1].encode()
                modified=(line[:call.col_offset]+b'_'+line[call.col_offset:]).decode()
                yield 'siblings',f'{peers[0]} converts {arg} with _{base}. Use the same imported conversion in {fn.name} before comparison.',''.join(lines[:call.lineno-1]+[modified]+lines[call.lineno:])
