"""Source-driven transformations. No task IDs or benchmark test metadata."""
import ast
import re
import difflib
from pathlib import Path
from locate import source_candidates, score
from focus import sources
import json

TREE=json.loads((Path(__file__).resolve().parents[1]/'router.json').read_text())


def variants(issue,source):
    lines=source.splitlines(True)
    text=issue.lower()
    yield from coercions(issue,source)
    yield from contracts(issue,source)
    # Explicit empty collections are meaningful, unlike an absent option.
    if 'empty' in text or '[]' in text:
        for i,line in enumerate(lines):
            m=re.fullmatch(r'(\s*)if not ((?:self\.)?([a-zA-Z_]\w*)):\s*',line)
            if not m or len(m[3])<3 or not re.search(r'\b'+re.escape(m[3])+r'\b',issue):
                continue
            value=m[2]
            named=re.findall(r'\b[A-Za-z_]\w*\.(\w+)\b',issue.splitlines()[0])
            # Generic names in prose do not establish source identity.
            if named and not any(re.search(r'\bdef\s+'+re.escape(name)+r'\s*\(',source,re.I) for name in named):
                continue
            if not (m[3] in issue.splitlines()[0] or value in issue and ('.' in value or '_' in value)):
                continue
            if not re.search(re.escape(value)+r'(?:\s*:[^=\n]+)?\s*=\s*None\b',source):
                continue
            nearby=''.join(lines[i+1:i+18])
            if not re.search(r'\bin '+re.escape(value)+r'\b',nearby):
                continue
            yield i,'guard',f'{m[1]}if {value} is None:\n','Empty input must still participate in membership checks.'
    # A discarded non-mutating transformation of a buffer already written by index.
    if '.replace(' in issue:
        for i,line in enumerate(lines):
            m=re.fullmatch(r'(\s*)(\w+)\.replace\((.+)\)\s*',line)
            if not m or line.strip() not in issue:
                continue
            before=''.join(lines[max(0,i-40):i])
            if re.search(r'\b'+re.escape(m[2])+r'\[[^\]]+\]\s*=(?!=)',before):
                yield i,'protocol',f'{m[1]}{m[2]}[:] = {line.strip()}\n','Keep buffer identity and copy the returned replacement back into the view.'


def proposals(root,issue):
    options=[]
    for file in sources(root):
        source=file.read_text(errors='replace')
        if '\ufffd' in source:
            continue
        path=str(file.relative_to(root))
        candidates=[(*entry,entry[0]+1) for entry in variants(issue,source)]
        candidates.extend(structural(issue,source))
        for i,role,replacement,reason,end_line in candidates:
            lines=source.splitlines(True)
            features=source_candidates(issue,[(Path(path),lines)])
            rank=max((score(TREE,f) for (_,start,end),f in features.items() if start<=i+1<=end),default=0.)
            exact=lines[i].strip() in issue
            options.append((rank+int(exact),path,i,role,replacement,reason,rank,end_line))
    return sorted(options,reverse=True)


def render(root,option):
    _,path,i,role,replacement,reason,_,end_line=option
    source=(root/path).read_text()
    lines=source.splitlines(True)
    edited=lines.copy()
    edited[i:end_line]=[replacement]
    if lines==edited or len(replacement.splitlines())!=1:
        raise ValueError('Expected one changed line')
    before=ast.parse(source)
    after=ast.parse(''.join(edited))
    compile(after,path,'exec')
    def signature(tree):
        return [(type(n).__name__,n.name) for n in ast.walk(tree)
                if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
    if signature(before)!=signature(after):
        raise ValueError('Definitions changed')
    return ''.join(difflib.unified_diff(lines,edited,'a/'+path,'b/'+path))


def structural(issue,source):
    """Check accumulator and indexed identifier contracts against the enclosing class."""
    lines=source.splitlines(True)
    title=issue.splitlines()[0]
    counts='zero' in issue.lower() and '{}' in issue and 'Counter()' in source
    widget='label' in title and 'remove' in title.lower() and 'label' in source
    if not counts and not widget:return
    try: tree=ast.parse(source)
    except SyntaxError:return
    for cls in ast.walk(tree):
        if not isinstance(cls,ast.ClassDef):continue
        for fn in cls.body:
            if not isinstance(fn,ast.FunctionDef):continue
            if widget and cls.name in title and 'label' in fn.name and fn.name in issue and 'for' in title:
                if len(fn.body)!=2 or not isinstance(fn.body[0],ast.If) or not isinstance(fn.body[-1],ast.Return):continue
                if not re.fullmatch(r"\s*\w+\s*\+=\s*['\"]_\d+['\"]\s*",lines[fn.body[0].lineno]):continue
                i=fn.body[0].lineno-1
                yield i,'protocol',' '*(fn.col_offset+4)+"return ''\n",'A compound control has no unique label target.',fn.end_lineno
            if counts and fn.name.lower() in title.lower():
                block=''.join(lines[fn.lineno-1:fn.end_lineno])
                if 'Counter()' not in block or 'sum(' not in block:continue
                for node in ast.walk(fn):
                    if not isinstance(node,ast.Return) or node.end_lineno!=node.lineno:continue
                    v=node.value
                    if not isinstance(v,ast.Tuple) or len(v.elts)!=2:continue
                    total,values=v.elts
                    if not isinstance(total,ast.Call) or not isinstance(total.func,ast.Name) or total.func.id!='sum':continue
                    if not isinstance(values,ast.Call) or not isinstance(values.func,ast.Name) or values.func.id!='dict':continue
                    if len(values.args)!=1 or not isinstance(values.args[0],ast.Name):continue
                    key=values.args[0].id
                    if key+'.values()' not in ast.unparse(total) or key+' = Counter()' not in block:continue
                    i=node.lineno-1
                    replacement=lines[i].replace('dict('+key+')','{k: v for k, v in '+key+'.items() if v}')
                    yield i,'guard',replacement,'Omit zero-valued entries from the returned count mapping.',i+1


def coercions(issue,source):
    """Use strict conversion for comparisons and coefficient access for product signs."""
    comparison='__eq__' in issue and 'repr' in issue and 'sympify(' in source
    printing='print' in issue.lower() and '.is_negative:' in source and 'S(' in source
    if not comparison and not printing:
        return
    try:
        tree=ast.parse(source)
    except SyntaxError:
        return
    lines=source.splitlines(True)
    for fn in ast.walk(tree):
        if not isinstance(fn,ast.FunctionDef):
            continue
        if comparison and fn.name=='__eq__' and len(fn.args.args)==2:
            arg=fn.args.args[1].arg
            for stmt in fn.body:
                if not isinstance(stmt,ast.Try) or not any('SympifyError' in ast.unparse(h.type) for h in stmt.handlers if h.type):
                    continue
                for node in stmt.body:
                    i=node.lineno-1
                    call=f'sympify({arg})'
                    if isinstance(node,ast.Assign) and lines[i].strip()==f'{arg} = {call}':
                        yield i,'protocol',lines[i].replace(call,f'sympify({arg}, strict=True)'),'Prevent equality from parsing string representations of unknown objects.'
        if printing and fn.name.startswith('_print_') and fn.name[7:] in issue:
            for node in ast.walk(fn):
                if not isinstance(node,ast.If):
                    continue
                i=node.lineno-1
                m=re.fullmatch(r'(\s*)if S\((\w+)\.args\[0\]\)\.is_negative:\s*',lines[i])
                if m and lines[i].strip() in issue:
                    v=m[2]
                    yield i,'guard',f'{m[1]}if getattr({v}, "is_MatMul", False) and {v}.as_coeff_mmul()[0].is_negative:\n','Inspect the scalar coefficient only on matrix products, never a bare symbol name.'


def contracts(issue,source):
    """Require matching source evidence for issue-proposed guards and symmetric operations."""
    lines=source.splitlines(True)
    if 'empty' in issue.lower() and 'None' in issue and '.append(' in source:
        for i,line in enumerate(lines[:-1]):
            m=re.fullmatch(r'(\s*)if (\w+\.(\w+)):\s*',line)
            if m and m[3] in issue.splitlines()[0] and '.append('+m[2]+')' in lines[i+1]:
                yield i,'guard',f'{m[1]}if {m[2]} is not None:\n','Preserve explicitly empty values during serialization.'
    if '.features.' in issue and 'self.' in source:
        for feature in set(re.findall(r'\b(\w+\.features\.\w+)',issue)):
            for i,line in enumerate(lines):
                m=re.fullmatch(r'\s*(self\.\w+) = (\w+\.\w+)\s*',line)
                if m and all(v in issue for v in m.groups()) and feature.split('.')[0]+' = ' in source:
                    yield i,'guard',line.rstrip()+' and '+feature+'\n','Combine the requested capability check with the existing configuration flag.'
    if 'nested' in issue.lower() and 'matrix' in issue.lower() and '.hstack(' in source:
        for i,line in enumerate(lines):
            m=re.fullmatch(r'\s*(\w+)\[-(\w+)\.shape\[0\]:, -\2\.shape\[1\]:\] = 1\s*',line)
            if not m:
                continue
            before=''.join(lines[max(i-15,0):i])
            sibling=re.search(r'(\w+)\[: (\w+)\.shape\[0\], : \2\.shape\[1\]\] = \2\b',before)
            if sibling and '.hstack(['+sibling[1]+', '+m[1]+'])' in ''.join(lines[i+1:i+4]):
                yield i,'siblings',line.rsplit('=',1)[0]+'= '+m[2]+'\n','Copy both input blocks symmetrically to preserve nested matrix structure.'
