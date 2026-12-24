"""Bounded signature and dependency retrieval on the selected in-memory snapshot."""
import json
from pathlib import Path
import re

DECL=re.compile(r'(?m)^[ \t]*(?:(?:export|default|async|public|private|internal|static|pub|final|mutating|open|unsafe|override|protected)\s+)*(?:def|func|fn|function)\s+(?:\([^()\n]*\)\s*)?([A-Za-z_]\w*)\s*(?:<[^>\n]+>)?\s*\(')
CALL=re.compile(r'\b([A-Za-z_]\w*)\s*\(')
IMPORT=re.compile(r'(?m)^[ \t]*(?:from\s+|import\s+|(?:pub )?use\s+|(?:const|let|var)\s+[^\n=]{1,100}=\s*require\()([^\n;]{1,280})')
WORD=re.compile(r'[A-Za-z_]\w*')


def signatures(text):
    for m in DECL.finditer(text):
        depth=1
        for pos in range(m.end(),min(len(text),m.start()+230)):
            c=text[pos]
            depth+=(c=='(')-(c==')')
            if not depth:
                tail=text[pos+1:pos+81].split('\n')[0].split('{')[0].split(';')[0].strip()
                if tail and not tail.startswith(('->',':')) and not m[0].strip().startswith('func '):
                    tail=''
                if tail.startswith(':') and not re.search(r'\bfunction\b',m[0]):
                    tail=''
                header=' '.join(text[m.start():pos+1].split())
                yield m[1],header+(' '+tail if tail else '')
                break



def commonjs_interface(path,peer,text):
    """Only narrow explicit, static shorthand exports. Leave dynamic modules alone."""
    import posixpath
    if Path(peer).suffix not in ('.js','.cjs') or Path(path).suffix not in ('.js','.cjs'):
        return None
    assignments=re.findall(r'(?m)^module\.exports\s*=\s*\{([^{}]{1,1200})\}\s*;?\s*\Z',text)
    if not assignments or len(re.findall(r'(?m)^module\.exports\b',text))!=1:
        return None
    keys=[k.strip() for k in assignments[0].rstrip().rstrip(',').split(',')]
    if not all(WORD.fullmatch(k) for k in keys):return None
    location=posixpath.relpath(peer,posixpath.dirname(path) or '.')
    if not location.startswith('../'):location='./'+location
    return set(keys),' via require('+json.dumps(location)+')'

class Module:
    def __init__(self,text):
        self.text=text
        self.signatures=dict(signatures(text))
        self.names=set(self.signatures)
        self.names.update(re.findall(r'(?m)^[ \t]*(?:(?:export|pub|public|default|abstract) +)*(?:class|const|var|let|type|interface|struct|enum|protocol) +([A-Za-z_]\w*)',text))
        self.refs=set(WORD.findall(text))
        self.tokens=tokens(text)
        self.calls=set(CALL.findall(text))-self.names
        self.imports=set(WORD.findall(' '.join(IMPORT.findall(text))))


def tokens(text):
    return {w.lower() for w in re.findall(r'[A-Za-z]{3,}',re.sub(r'([a-z])([A-Z])',r'\1 \2',text))}


def arity(args):
    if any(c in args for c in '()<>[]{}*=' + chr(34) + chr(39)):return None
    return len([a for a in args.split(',') if a.strip()])


def binding(a,b,terms):
    agreement=set()
    overlap=set()
    for name in sorted(a.calls & b.signatures.keys())[:8]:
        args=b.signatures[name].split(name+'(',1)[-1].rsplit(')',1)[0]
        overlap.update(tokens(args)&(terms|a.tokens))
        n=arity(args)
        if n is None:continue
        m=re.search(r'\b'+re.escape(name)+r'\s*\(([^()]{0,220})\)',a.text)
        if m and (count:=arity(m[1])) is not None:
            agreement.add(1 if n==count else -1)
    return sum(agreement),min(len(overlap),4)


def features(path,target,peer,item,terms):
    used=target.refs & item.names
    calls=item.refs & target.names
    a,b=Path(path),Path(peer)
    return (int(b.stem in target.imports),int(a.stem in item.imports),
            int(bool(target.calls & item.names)),int(bool(item.calls & target.names)),
            int(bool(used)),int(bool(calls)),int(a.parent==b.parent),
            int(bool({s.lower() for s in item.names} & terms)),int(a.suffix==b.suffix),*binding(target,item,terms),*binding(item,target,terms))


def weights():
    raw=json.loads(Path(__file__).with_name('code-links.json').read_text())
    return tuple(raw['weights'])


def lookup(path,files,goal,budget,visual,protected,cache=None):
    cache={} if cache is None else cache
    for key,text in files.items():
        if key not in cache or cache[key].text is not text:
            cache[key]=Module(text)
    model=weights()
    terms=set(WORD.findall(goal.lower()))
    target=cache[path]
    ranked=[]
    for peer in files:
        if peer==path:continue
        other=cache[peer]
        x=features(path,target,peer,other,terms)
        score=sum(w*v for w,v in zip(model,x,strict=True))
        ranked.append((-score,peer,x))
    result=[]
    for _,peer,x in sorted(ranked):
        other=cache[peer]
        interface=commonjs_interface(path,peer,other.text)
        public,hint=interface or (other.names,'')
        keys=sorted(public,key=lambda n:(n not in target.calls,n not in target.refs,n.lower() not in terms,n))
        used=sorted(target.names & other.refs)
        traits=visual(other.text) if any(x[:6]) or Path(peer).stem in target.refs else ''
        suffix=(' (uses '+', '.join(used[:4])+')' if used else '')+(' ['+traits+']' if traits else '')
        suffix=hint+suffix
        label=peer+': '
        if len(label+suffix)>budget:continue
        parts=[]
        for key in keys[:10]:
            sig=other.signatures.get(key,'') if interface or key in target.refs or key.lower() in terms else ''
            if not sig or protected(sig) or len(sig)>min(220,budget-len(label+suffix)):
                sig=key
            if len(label+', '.join(parts+[sig])+suffix)>min(budget,340):break
            parts.append(sig)
        line=label+', '.join(parts)+suffix
        if not protected(line):
            result.append(line)
            budget-=len(line)+1
        if budget<5:break
    return '\n'.join(result)


def requested_peer(goal, peers):
    """Only enforce explicitly named, unambiguous call dependencies."""
    if re.search(r"(?i)\b(?:not|never|avoid|without|don't|instead|remove|replace|mock)\b",goal):
        return
    requests=set(re.findall(r'(?i)\b(?:use|using|call|calling|import|require)\s+(?:the\s+)?(?:existing\s+)?[`]?([A-Za-z_]\w*)\b',goal))
    matches=[]
    for line in peers.splitlines():
        path,sep,label=line.partition(': ')
        if not sep:continue
        for name in requests:
            if re.search(r'\b(?:def|fn|func|function)\s+'+re.escape(name)+r'\s*\(',label):
                matches.append((name,path))
    if len(matches)==1:
        return matches[0]


def dependency_note(peer,current="",files=None):
    name,path=peer
    binding='Use the existing project import conventions.'
    if files and path in files and current in files:
        here,there=Path(current),Path(path)
        if here.parent==there.parent and here.suffix==there.suffix:
            if here.suffix=='.go':
                packages=[re.search(r'(?m)^package\s+(\w+)',files[p]) for p in (current,path)]
                if all(packages) and packages[0][1]==packages[1][1]:
                    binding='Same Go package. Call directly, no import or qualifier.'
            elif here.suffix in ('.js','.cjs') and re.fullmatch(r'[A-Za-z0-9_-]+',there.stem):
                exports=re.search(r'(?m)^\s*module\.exports\s*=\s*\{([^{}]*)\}',files[path])
                if (exports and name in [key.strip() for key in exports[1].split(',')]
                        and 'module.exports' in files[current] and not re.search(r'(?m)^\s*(import|export)\b',files[current])):
                    binding=f"CommonJS. Include const {{ {name} }} = require('./{there.name}'); unless already bound. Keep module.exports."
            elif here.suffix=='.py' and there.stem.isidentifier() and '/' not in path:
                binding=f'Use from {there.stem} import {name} unless already bound.'
    return (f'Required call: {name} from {path}. {binding} '
            'Do not shadow or reimplement it. Preserve all output requirements from the task.\n')


def shadowed_call(code):
    """Flag a local assignment that reads its own unbound callee."""
    import ast
    import textwrap
    try:
        tree=ast.parse(textwrap.dedent(code))
    except (SyntaxError,ValueError,RecursionError):
        return
    for fn in ast.walk(tree):
        if not isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
        bound={a.arg for a in ast.walk(fn.args) if isinstance(a,ast.arg)}
        if any(isinstance(n,(ast.Global,ast.Nonlocal,ast.Import,ast.ImportFrom,ast.ClassDef)) or
               (n is not fn and isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))) for n in ast.walk(fn)):
            continue
        for stmt in fn.body:
            if isinstance(stmt,ast.Assign) and len(stmt.targets)==1 and isinstance(stmt.targets[0],ast.Name):
                name=stmt.targets[0].id
                if name not in bound and direct_call(stmt.value,name):
                    return (f'{fn.name} shadows callable {name}. Assign the result of {name} to a distinct '
                            'local variable and update its consumers. Preserve the callable.')
            bound.update(n.id for n in ast.walk(stmt) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store))


def direct_call(node,name):
    import ast
    return isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id==name


def rebuild_note():
    return ('Two attempts failed. Work forward from the original requirements. For every output, '
            'identify its source and track it separately from input size and intermediate values. '
            'Check initial state, every transition and final return against the examples. '
            'Preserve existing interfaces. Implement the general behavior, without test-specific constants.\n')


def restore_callable(code):
    """Rename one unambiguous local result. Leave nested or dynamic scope to review."""
    import ast
    if not shadowed_call(code):
        return code
    try:
        tree=ast.parse(code)
    except (SyntaxError,ValueError,RecursionError):
        return code
    for fn in tree.body:
        if not isinstance(fn,ast.FunctionDef) or not shadowed_call(ast.get_source_segment(code,fn)):
            continue
        nodes=list(ast.walk(fn))
        if any(isinstance(n,(ast.Lambda,ast.comprehension,ast.Delete,ast.ExceptHandler,ast.Match,
                             ast.NamedExpr,ast.JoinedStr)) or (isinstance(n,ast.Call) and
               getattr(n.func,'id','') in {'locals','vars','eval','exec'}) for n in nodes):
            continue
        for stmt in fn.body:
            if not isinstance(stmt,ast.Assign) or len(stmt.targets)!=1 or not isinstance(stmt.targets[0],ast.Name):
                continue
            target=stmt.targets[0]
            name=target.id
            if not direct_call(stmt.value,name) or any(isinstance(n,ast.arg) and n.arg==name for n in nodes):
                continue
            refs=[n for n in nodes if isinstance(n,ast.Name) and n.id==name and n is not stmt.value.func]
            if (not any(isinstance(n.ctx,ast.Load) for n in refs) or
                any(n is not target and (not isinstance(n.ctx,ast.Load) or n.lineno<=stmt.end_lineno) for n in refs)
                or any(isinstance(n,ast.Call) and n is not stmt.value and direct_call(n,name) for n in nodes)):
                continue
            new=name+'_result'
            if new in code:continue
            lines=code.encode().splitlines(keepends=True)
            for n in sorted(refs,key=lambda n:(n.lineno,n.col_offset),reverse=True):
                line=lines[n.lineno-1]
                if line[n.col_offset:n.end_col_offset]!=name.encode():return code
                lines[n.lineno-1]=line[:n.col_offset]+new.encode()+line[n.end_col_offset:]
            return b''.join(lines).decode()
    return code
