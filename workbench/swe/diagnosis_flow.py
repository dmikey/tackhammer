"""High-confidence repairs for a public option and its internal consumer."""
import ast
import re
from pathlib import Path


def option_site(root,issue):
    if not re.search(r'(?i)\b(?:list|multiple|more than one|comma.separated)\b',issue):return
    keys=set(re.findall(r'(?i)(?<![\w-])([a-z]\w*(?:-\w+)+)(?![\w-])',issue.splitlines()[0]))
    if len(keys)!=1:return
    key=keys.pop()
    literal=re.compile(r"""['"]"""+re.escape(key)+r"""['"]\s*:\s*([A-Za-z_]\w*)\b""")
    hits=[]
    for index,p in enumerate(root.rglob('*.py')):
        if index>=6000:return
        if p.name.startswith('test_') or any(s.startswith('.') or s in ('tests','vendor','build') for s in p.relative_to(root).parts):continue
        if p.is_symlink() or not p.is_file() or p.stat().st_size>600000:continue
        text=p.read_text(errors='replace')
        if key not in text:continue
        funcs=set(literal.findall(text))
        if len(funcs)!=1:continue
        fn=funcs.pop()
        if 'def '+fn+'(' not in text or '.'+key.replace('-','_') not in text:continue
        try: tree=ast.parse(text)
        except (ValueError,SyntaxError,RecursionError):continue
        for node in tree.body:
            if isinstance(node,ast.FunctionDef) and node.name==fn:
                hits.append((str(p.relative_to(root)),node.lineno,node.end_lineno))
                if len(hits)>1:return
    return hits[0] if hits else None


def collection_edit(source,start,issue):
    """Reuse a sibling converter when a scalar option becomes a set."""
    tree=ast.parse(source)
    fn=next((x for x in tree.body if isinstance(x,ast.FunctionDef) and x.lineno==start),None)
    if not fn or len(fn.args.args)!=1 or not fn.returns:return
    if not any(isinstance(n,ast.Name) and n.id in ('set','Set') for n in ast.walk(fn.returns)):return
    key=next((s for s in re.findall(r'\b\w+(?:-\w+)+\b',issue.splitlines()[0]) if s in source),None)
    if not key:return
    arg=fn.args.args[0].arg
    returns=[n for n in ast.walk(fn) if isinstance(n,ast.Return)]
    identity=[r for r in returns if isinstance(r.value,ast.Name) and r.value.id==arg]
    defaults=[r for r in returns if isinstance(r.value,ast.Constant) and type(r.value.value)==str]
    if len(returns)!=2 or len(identity)!=1 or len(defaults)!=1:return
    conversions=set()
    for sibling in tree.body:
        if not isinstance(sibling,ast.FunctionDef) or len(sibling.args.args)!=1 or sibling.args.args[0].arg!=arg:continue
        for ret in sibling.body:
            if not isinstance(ret,ast.Return) or not isinstance(ret.value,ast.SetComp):continue
            if not any(isinstance(n,ast.Attribute) and n.attr=='split' and isinstance(n.value,ast.Name) and n.value.id==arg for n in ast.walk(ret.value)):continue
            if any(isinstance(n,ast.Call) and not (isinstance(n.func,ast.Attribute) and n.func.attr in ('strip','split')) for n in ast.walk(ret.value)):continue
            conversions.add(ast.unparse(ret.value))
    if len(conversions)!=1:return
    matches=[n for n in ast.walk(tree) if isinstance(n,ast.Compare) and len(n.ops)==1 and isinstance(n.ops[0],ast.Eq)
             and isinstance(n.comparators[0],ast.Attribute) and n.comparators[0].attr==key.replace('-','_')]
    if len(matches)!=1:return
    comp=matches[0]
    changes=[(identity[0].value,conversions.pop()),(defaults[0].value,'{'+ast.unparse(defaults[0].value)+'}'),
             (comp,ast.unparse(comp.left)+' in ('+ast.unparse(comp.comparators[0])+' or ())')]
    lines=source.splitlines(True)
    for node,replacement in changes:
        if node.lineno!=node.end_lineno:return
        i=node.lineno-1
        line=lines[i].encode()
        lines[i]=(line[:node.col_offset]+replacement.encode()+line[node.end_col_offset:]).decode()
    return ''.join(lines)


def reader_edit(source,issue,requirement):
    """Expose read-only text/binary choice without passing bare format flags to open."""
    if not requirement or not all(re.search(r'(?i)\b'+w+r'\b',issue) for w in ('binary','text','mode')):return
    fn=requirement.target
    if not isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)) or not fn.args.args:return
    if fn.args.vararg or fn.args.kwarg or fn.args.kwonlyargs:return
    if any(isinstance(n,(ast.Name,ast.arg)) and getattr(n,'id',getattr(n,'arg',None)) in ('open','mode','text') and not isinstance(getattr(n,'ctx',None),ast.Load) for n in ast.walk(fn)):return
    calls=[n for n in ast.walk(fn) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='open']
    if len(calls)!=1 or len(calls[0].args)!=1 or calls[0].keywords:return
    call=calls[0]
    if call.lineno!=call.end_lineno or not isinstance(call.args[0],ast.Name):return
    lines=source.splitlines(True)
    last=fn.args.args[-1].end_lineno
    if last>=len(lines) or not lines[last-1].rstrip().endswith(',') or not lines[last].strip().startswith(')'):return
    indent=lines[last-1].split(lines[last-1].lstrip())[0]
    params=['*','text: bool = True']
    flag='text'
    # A concrete shorthand in the request is also a public compatibility requirement.
    if re.search(r"""\bmode\s*=\s*['"]r?[bt]['"]""",issue):
        params.append('mode: str = ""')
    at=call.end_col_offset-1
    line=lines[call.lineno-1].encode()
    if len(params)>2:
        if any(n.id=='mode' for n in ast.walk(fn) if isinstance(n,ast.Name)):return
        indent_call=lines[call.lineno-1].split(lines[call.lineno-1].lstrip())[0]
        if not lines[call.lineno-1].lstrip().startswith("with "):return
        guard=(indent_call+'if mode not in ("", "r", "rt", "t", "rb", "b"):\n'
               +indent_call+'    raise ValueError("Expected a read-only file mode")\n'
               +indent_call+'if mode:\n'+indent_call+'    text = "b" not in mode\n')
    else:guard=''
    lines[call.lineno-1]=guard+(line[:at]+(', "r" if '+flag+' else "rb"').encode()+line[at:]).decode()
    lines.insert(last,''.join(indent+param+',\n' for param in params))
    return ''.join(lines)
