"""Rank observable source evidence and keep repair prompts small."""
import re
from pathlib import Path


def frames(issue):
    for match in reversed(list(re.finditer(
            r'File "([^"]+\.py)", line (\d+), in (\w+)\s*\n([^\n]*)', issue))):
        yield match[1].replace('\\','/'), int(match[2]), match[3], match[4].strip()


def trace_line(path, source, issue):
    lines = source.splitlines()
    for file, number, method, code in frames(issue):
        if not ('/'+file).endswith('/'+path):
            continue
        matches = [i for i,line in enumerate(lines,1) if line.strip()==code]
        if matches:
            return min(matches,key=lambda i:abs(i-number))
        if 1 <= number <= len(lines) and any(re.match(r'\s*def '+re.escape(method)+r'\(',l)
                                               for l in lines[max(0,number-100):number]):
            return number


def hunk(path, source, issue):
    """Only accept one unified replacement with unique, exact context."""
    blocks = re.split(r'(?m)^diff --git ',issue.replace('\r\n','\n'))
    for block in blocks:
        if not re.search(r'(?m)^\+\+\+ b/'+re.escape(path)+r'$',block):
            continue
        headers = list(re.finditer(r'(?m)^@@ -\d+,(\d+) \+\d+,(\d+) @@.*\n',block))
        if len(headers)!=1:
            continue
        header = headers[0]
        old, new = [], []
        for row in block[header.end():].splitlines():
            if not row or row[0] not in ' +-':
                break
            if row[0]!='+': old.append(row[1:])
            if row[0]!='-': new.append(row[1:])
        if (len(old),len(new)) != tuple(map(int,header.groups())) or old==new or not new:
            continue
        if len(old)<3 or len(new)>36 or old[0]!=new[0] or old[-1]!=new[-1]:
            continue
        lines = source.splitlines()
        hits = [i for i in range(len(lines)) if lines[i:i+len(old)]==old]
        if len(hits)==1:
            i=hits[0]
            return '\n'.join(lines[:i]+new+lines[i+len(old):])+('\n' if source.endswith('\n') else '')


def explicit_location(root, issue, paths=None):
    # Resolve only existing, unambiguous project paths. No reads of supplied absolute paths.
    requested = {file.rsplit('/',1)[-1] for file,*_ in frames(issue)}
    requested.update(Path(name).name for name in re.findall(r'(?m)^\+\+\+ b/([^\r\n]+)',issue))
    if not requested:
        return
    root = root.resolve()
    files = {}
    for p in (root.rglob('*.py') if paths is None else paths):
        if p.name not in requested:
            continue
        rel = p.relative_to(root)
        if any(s.startswith(('.','test')) or s in ('doc','examples','venv','build') for s in rel.parts):
            continue
        if p.resolve()!=p or not p.is_file() or p.stat().st_size>1500000:
            continue
        files.setdefault(p.name,[]).append(str(rel))
    for name in re.findall(r'(?m)^\+\+\+ b/([^\r\n]+)',issue):
        if name in files.get(Path(name).name,[]) and hunk(name,(root/name).read_text(),issue):
            return name,1,1
    for file, _, _, _ in frames(issue):
        paths = [p for p in files.get(Path(file).name,[]) if ('/'+file).endswith('/'+p)]
        if len(paths)==1:
            path=paths[0]
            line=trace_line(path,(root/path).read_text(),issue)
            if line:
                return path,max(1,line-7),line


def brief(task):
    if len(task)<=550 or not task.strip():
        return task
    rows = [line.strip() for line in task.splitlines() if line.strip()]
    # Keep the request and the last diagnostic or expected behavior.
    return rows[0][:180]+'\n'+'\n'.join(rows[1:])[:180]+'\n…\n'+task[-250:]


def related_method(root, path, source, task):
    """Find a two-argument predicate on a peer type already used in the failing method."""
    import ast
    failure = trace_line(path,source,task)
    if not failure or not re.search(r'\b(same|equal|equals|equivalent|matches)\b',task,re.I):
        return
    terms = set(re.findall(r'[a-z]{4,}',task.splitlines()[0].lower()))
    functions = [f for f in ast.walk(ast.parse(source)) if isinstance(f,ast.FunctionDef)
                 and f.lineno <= failure <= f.end_lineno]
    if not functions:
        return
    body = '\n'.join(source.splitlines()[functions[-1].lineno-1:failure])
    comparisons = [n for n in ast.walk(functions[-1]) if isinstance(n,ast.Compare)
                   and n.lineno==failure-1 and len(n.ops)==1 and isinstance(n.ops[0],(ast.Eq,ast.NotEq))
                   and isinstance(n.left,ast.Name) and isinstance(n.comparators[0],ast.Name)]
    if len(comparisons)!=1:
        return
    cmp = comparisons[0]
    a,b = cmp.left.id,cmp.comparators[0].id
    prefix = a.split('_')[-1]
    if len(prefix)<3 or prefix!=b.split('_')[-1]:
        return
    matches=set()
    folder = (root/path).parent
    if not folder.is_relative_to(root) or folder.resolve()!=folder:
        return
    for peer in sorted(folder.glob('*.py'))[:64]:
        if peer.resolve()!=peer or not peer.is_file() or peer.name.startswith(('test','.')) or peer.stat().st_size>300000:
            continue
        text = peer.read_text(errors='replace')
        if not any(word+'_' in text for word in terms):
            continue
        try:
            classes = ast.parse(text).body
        except SyntaxError:
            continue
        for cls in classes:
            if not isinstance(cls,ast.ClassDef):
                continue
            # Require an existing receiver and a method named by the issue.
            for getter in set(re.findall(r'self\.(get_\w+)\(\)\.',body)):
                if getter[4:].replace('_','')!=cls.name.lower():
                    continue
                for fn in cls.body:
                    if not isinstance(fn,ast.FunctionDef) or len(fn.args.args)!=3 or fn.decorator_list:
                        continue
                    if not (terms & set(fn.name.split('_'))) or not all(arg.arg.startswith(prefix) for arg in fn.args.args[1:]):
                        continue
                    if not any(word in fn.name.split('_') for word in ('same','equal','equals','equivalent','matches')):
                        continue
                    negation = 'not ' if isinstance(cmp.ops[0],ast.NotEq) else ''
                    matches.add(f'{negation}self.{getter}().{fn.name}({a}, {b})')
    if len(matches)==1:
        expression=ast.get_source_segment(source,cmp)
        if source.count(expression)==1:
            return source.replace(expression,matches.pop())


def repeated_site(source, start, end, issue):
    """Find parallel branches checking the same input inside a long function."""
    import ast
    names = set(re.findall(r'\w{4,}',issue.lower()))
    lines = source.splitlines()
    checks = {}
    tree=ast.parse(source)
    functions = [f for f in ast.walk(tree) if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef))]
    for node in ast.walk(tree):
        if isinstance(node,ast.If) and any(isinstance(n,ast.Call) for n in ast.walk(node.test)) and start<=node.lineno<=end and node.test.end_lineno==node.lineno:
            text = lines[node.lineno-1].strip()
            if any("_" in word and word.rstrip('s') in text.lower() for word in names):
                owners = [f.lineno for f in functions if f.lineno<=node.lineno<=f.end_lineno]
                if owners:
                    checks.setdefault((max(owners),text),[]).append(node.lineno)
    pairs = [sorted(v) for v in checks.values() if len(v)==2 and abs(v[1]-v[0])<18
             and lines[v[0]-1]==lines[v[1]-1]]
    return pairs[0] if len(pairs)==1 else []


def inherited_layout(root, path, source, issue):
    """Find a stateless base breaking a requested slotted hierarchy.
    Reuse only an empty declaration observed in the same hierarchy.
    """
    import ast
    if '__slots__' not in issue or '__dict__' not in issue:
        return
    pending = [(root/path, c.name) for c in ast.parse(source).body
               if isinstance(c,ast.ClassDef) and re.search(r'\b'+re.escape(c.name)+r'\b',issue)]
    if len(pending)!=1:
        return
    seen, candidates, examples = set(), [], set()
    while pending:
        file,name = pending.pop()
        if (file,name) in seen:
            continue
        if len(seen)>=32 or file.resolve()!=file or not file.is_relative_to(root):
            return
        if not file.is_file() or file.stat().st_size>1500000:
            continue
        seen.add((file,name))
        text=file.read_text()
        module=ast.parse(text)
        cls=next((n for n in module.body if isinstance(n,ast.ClassDef) and n.name==name),None)
        if not cls:
            continue
        fields=[n for n in cls.body if isinstance(n,ast.Assign) and len(n.targets)==1
                and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='__slots__']
        if fields:
            for field in fields:
                if isinstance(field.value,ast.Tuple) and not field.value.elts:
                    examples.add(ast.unparse(field))
            imports={}
            for stmt in module.body:
                if isinstance(stmt,ast.ImportFrom) and stmt.module and stmt.level<=len(file.parents):
                    folder=file.parents[stmt.level-1] if stmt.level else root
                    for alias in stmt.names:
                        imports[alias.asname or alias.name]=(folder.joinpath(*stmt.module.split('.')).with_suffix('.py'),alias.name)
            for base in cls.bases:
                if isinstance(base,ast.Name) and base.id!='object':
                    pending.append(imports.get(base.id,(file,base.id)))
        elif (len(seen)>1 and not cls.bases and not cls.decorator_list and not cls.keywords
              and not any(isinstance(n,ast.Attribute) and isinstance(n.ctx,ast.Store)
                          or isinstance(n,ast.FunctionDef) and n.name in ('__init__','__setattr__')
                          for n in ast.walk(cls))):
            candidates.append((file,text,cls))
    if len(candidates)==len(examples)==1:
        file,text,cls=candidates[0]
        pos=cls.body[0].end_lineno if ast.get_docstring(cls) else cls.body[0].lineno-1
        if pos<cls.lineno:
            return
        lines=text.splitlines(True)
        lines.insert(pos,' '*cls.body[0].col_offset+examples.pop()+'\n')
        return str(file.relative_to(root)),''.join(lines)


def specified_quantity(task, line):
    """Recover the requested measure between two bounds only if the code uses one of them."""
    identifiers = set(re.findall(r"\w+",line))
    matches = {quantity for lower, quantity, upper in re.findall(
        r'\b(\w+)\s*(?:<=?|≤)\s*(\w+)(?:\([^()]*\))?\s*(?:<=?|≤)\s*(\w+)\b', task)
        if lower in identifiers or upper in identifiers}
    if len(matches)==1:
        return matches.pop().replace('_',' ')


def narrow_guard(source, proposed):
    """Scope an added precondition to a repeated terminal branch.

    If the original edit gates a shared calculation, look for an earlier
    identical return already protected by the requested precondition.
    """
    import ast
    before, after = source.splitlines(True), proposed.splitlines(True)
    if len(before)!=len(after):
        return
    changes = [i for i,(a,b) in enumerate(zip(before,after),1) if a!=b]
    if len(changes)!=1:
        return
    def same(a,b):
        return ast.dump(a)==ast.dump(b)
    def guard(tree):
        return next((n for n in ast.walk(tree) if isinstance(n,ast.If) and n.lineno==changes[0]),None)
    tree = ast.parse(source)
    old,new = guard(tree),guard(ast.parse(proposed))
    if not (old and new and len(old.orelse)==1 and isinstance(old.orelse[0],ast.Raise)
            and isinstance(new.test,ast.BoolOp) and isinstance(new.test.op,ast.And)
            and len(new.test.values)==2 and same(old.test,new.test.values[0])):
        return
    required = new.test.values[1]
    for fn in ast.walk(tree):
        if not isinstance(fn,ast.FunctionDef) or old not in fn.body:
            continue
        terminals = [n for n in fn.body if isinstance(n,ast.If) and not n.orelse
                     and isinstance(n.body[-1],ast.Return)]
        for a in terminals:
            if a.lineno>=old.lineno or not isinstance(a.test,ast.Compare) or len(a.test.ops)!=2:
                continue
            suffix = ast.Compare(left=a.test.comparators[0],ops=a.test.ops[1:],comparators=a.test.comparators[1:])
            if not same(suffix,required):
                continue
            for b in terminals:
                if not isinstance(b.test,ast.Compare) or b.lineno<=old.end_lineno or not same(a.body[-1],b.body[-1]) or b.end_lineno!=b.lineno+1:
                    continue
                indent = before[b.lineno-1][:b.col_offset]
                error = old.orelse[0]
                body = before[error.lineno-1:error.end_lineno]
                if error.col_offset!=b.col_offset+4 or not body[-1].endswith('\n'):
                    continue
                newline = '\r\n' if before[b.lineno-1].endswith('\r\n') else '\n'
                guard = indent+'    if not ('+ast.unparse(required)+'):'+newline
                nested = ['    '+body[0], *body[1:]]
                return ''.join(before[:b.lineno]+[guard]+nested+before[b.lineno:])


def peer_checks(source, failure, directory):
    """Offer the model repeated validation predicates from nearby modules."""
    import ast
    rows = source.splitlines()
    if failure < 2 or not rows[failure-1].lstrip().startswith('raise '):
        return
    line = rows[failure-2].strip()
    m = re.fullmatch(r'if any\(.+ for (\w+) in (\w+)\):', line)
    if not m:
        return
    name, collection = m.groups()
    choices = set()
    if directory.is_symlink():
        return
    for file in sorted(directory.glob('*.py'))[:32]:
        if file.name.startswith(('.', 'test')) or file.is_symlink() or not file.is_file() or file.stat().st_size>250000:
            continue
        try:
            tree = ast.parse(file.read_text())
        except (OSError,SyntaxError,UnicodeError):
            continue
        for node in ast.walk(tree):
            if not (isinstance(node,ast.If) and isinstance(node.body[0],ast.Raise)
                    and isinstance(node.test,ast.BoolOp) and isinstance(node.test.op,ast.Or)):
                continue
            attrs = []
            for test in node.test.values:
                if (isinstance(test,ast.Compare) and isinstance(test.left,ast.Attribute)
                        and isinstance(test.left.value,ast.Name) and len(test.ops)==1
                        and isinstance(test.ops[0],ast.Is) and isinstance(test.comparators[0],ast.Constant)
                        and isinstance(test.comparators[0].value,bool) and not test.left.attr.startswith('_')):
                    attrs.append((test.left.attr,test.comparators[0].value))
            if len(attrs)==len(node.test.values) and len(set(attrs))==1:
                attr,flag = attrs[0]
                choices.add(f'if any({name}.{attr} is {flag} for {name} in {collection}):')
    if 1<=len(choices)<=6 and line not in choices:
        return failure-1,line,sorted(choices)


def operator_sites(root, issue, paths=None):
    """Find visitor methods by the operation in a reported expression and module hints."""
    import ast
    title = issue.splitlines()[0][:512] if issue else ''
    modules = set(re.findall(r'\b[a-zA-Z_]\w*(?:\.\w+)+\b',issue))
    if not modules or len(modules)>64:
        return []
    ops = set()
    for chunk in re.findall(r'[\w.]+(?:[+*/%&|^-][\w.()+*/%&|^-]+)',title):
        try:
            expr = ast.parse(chunk,mode='eval').body
        except SyntaxError:
            continue
        if isinstance(expr,ast.BinOp):
            ops.add(type(expr.op).__name__.lower())
    if not ops:
        return []
    matches = []
    for p in (sorted(root.rglob('*.py')) if paths is None else paths):
        rel = p.relative_to(root)
        if any(x.startswith(('.', 'test')) or x in ('examples','doc','venv','build','node_modules','vendor','dist','fixtures') for x in rel.parts):
            continue
        module = '.'+str(rel.with_suffix('')).replace('/','.')+'.'
        if not any('.'+hint+'.' in module for hint in modules):
            continue
        if p.resolve()!=p or not p.is_file() or p.stat().st_size>1500000:
            continue
        try:
            tree = ast.parse(p.read_text())
        except (OSError, SyntaxError, UnicodeError):
            continue
        for fn in ast.walk(tree):
            if isinstance(fn,ast.FunctionDef) and fn.name.lower().split('_')[-1] in ops:
                matches.append((str(rel),fn.lineno,fn.end_lineno))
    return matches


def notation_sites(root,issue):
    """Link a command in a quoted expression to a project conversion routine."""
    import ast
    commands = set(re.findall(r'\\([A-Za-z]{3,})\b',issue))
    modules = re.findall(r'(?m)^\s*(?:>>> )?from ([\w.]+) import ',issue)
    if len(commands)!=1 or not modules:
        return []
    command = commands.pop()
    matches = set()
    for module in modules[:12]:
        if any(part in ('vendor','fixtures','node_modules','dist','build') for part in module.split('.')):
            continue
        if not all(part.isidentifier() and not part.startswith('test') for part in module.split('.')):
            continue
        folder = root.joinpath(*module.split('.'))
        if len(module)>240 or folder.resolve()!=folder or not folder.is_dir() or folder==root:
            continue
        for path in sorted(folder.glob('*.py'))[:64]:
            if path.name.startswith(('.', 'test')) or path.is_symlink() or path.stat().st_size>500000:
                continue
            try:
                tree = ast.parse(path.read_text())
            except (OSError,SyntaxError,UnicodeError):
                continue
            for f in tree.body:
                if isinstance(f,ast.FunctionDef) and f.name.endswith('_'+command):
                    matches.add((str(path.relative_to(root)),f.lineno,f.end_lineno))
    return sorted(matches)


def separating_test(examples, counterexamples):
    """Synthesize a unique str predicate from positive and negative examples."""
    if not examples or not counterexamples:
        return
    tests = [name for name in dir(str) if name.startswith('is') and callable(getattr(str,name))
             and all(getattr(str,name)(s) for s in examples)
             and not any(getattr(str,name)(s) for s in counterexamples)]
    if len(tests)==1:
        return tests[0]


def tokenizer_guard(source, issue):
    """Preserve unmatched inputs using a tokenizer's existing passthrough branch."""
    import ast
    if not re.search(r'\b(?:pars\w*|token\w*|lex\w*)\b',issue,re.I):
        return
    samples = re.findall(r"""['"]([^'"\n]{1,64})['"]""",issue)
    witnesses = [s for s in samples if s.isidentifier() and not s.isascii()]
    if not witnesses:
        return
    tree = ast.parse(source)
    edits = []
    for cls in tree.body:
        if not isinstance(cls,ast.ClassDef):
            continue
        # Only infer coverage of a simple literal grammar. Never run regexes
        # from a project or execute the failing example.
        grammars = {a.targets[0].id for a in cls.body if isinstance(a,ast.Assign)
                    and isinstance(a.targets[0],ast.Name) and isinstance(a.value,ast.Constant)
                    and isinstance(a.value.value,str)
                    and re.fullmatch(r'\[(?:a-zA-Z|A-Za-z)_?\]\[(?:a-zA-Z|A-Za-z)(?:0-9|\\d)_?\]\*',a.value.value)}
        if not grammars:
            continue
        providers = set()
        for fn in cls.body:
            if isinstance(fn,ast.FunctionDef) and any(isinstance(n,ast.Attribute) and n.attr in grammars
                    for n in ast.walk(fn)) and any(isinstance(n,ast.Attribute) and n.attr=='compile'
                    for n in ast.walk(fn)):
                providers.add(fn.name)
        for fn in cls.body:
            if not isinstance(fn,ast.FunctionDef):
                continue
            patterns = {a.targets[0].id for a in fn.body if isinstance(a,ast.Assign)
                        and isinstance(a.targets[0],ast.Name) and isinstance(a.value,ast.Call)
                        and isinstance(a.value.func,ast.Attribute) and a.value.func.attr in providers}
            for node in ast.walk(fn):
                if not isinstance(node,ast.IfExp) or node.lineno!=node.end_lineno:
                    continue
                test,call,other = node.test,node.body,node.orelse
                if not (isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute)
                        and call.func.attr=='findall' and isinstance(call.func.value,ast.Name)
                        and call.func.value.id in patterns and len(call.args)==1 and isinstance(call.args[0],ast.Name)):
                    continue
                x = call.args[0].id
                if ast.unparse(test)!=f'isinstance({x}, str)' or ast.unparse(other)!=f'[{x}]':
                    continue
                # Require all printable ASCII input, including punctuation and
                # separators, to keep its current behavior.
                method = separating_test([chr(n) for n in range(32,127)],witnesses)
                if method:
                    edits.append((test,f'{x}.{method}()'))
    if len(edits)==1:
        test, extra = edits[0]
        rows = source.splitlines(True)
        row = rows[test.lineno-1].encode()
        rows[test.lineno-1] = (row[:test.end_col_offset]+b' and '+extra.encode()+row[test.end_col_offset:]).decode()
        return ''.join(rows)


def recursion_example(issue, files):
    """Resolve a single Python reproducer against public package exports."""
    import ast
    if 'RecursionError' not in issue:
        return
    blocks = re.findall(r'```(?:python|py)?[ \t]*\r?\n(.*?)```',issue,re.S)
    if len(blocks)!=1 or len(blocks[0])>2048:
        return
    try:
        tree = ast.parse(blocks[0].strip())
    except SyntaxError:
        return
    if not tree.body or not isinstance(tree.body[-1],ast.Expr):
        return
    if not all(isinstance(s,(ast.Import,ast.ImportFrom,ast.Assign,ast.Expr)) for s in tree.body):
        return
    prefix = ''
    if not any(isinstance(s,(ast.Import,ast.ImportFrom)) for s in tree.body):
        calls = {n.func.id for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)}
        packages = [p.split('/')[0] for p in files if re.fullmatch(r'[A-Za-z]\w*/__init__\.py',p)
                    and not p.startswith('test')]
        if not calls or len(packages)!=1:
            return
        prefix = f"from {packages[0]} import {', '.join(sorted(calls))}\n"
    return prefix+blocks[0].strip()


# Executed only by the isolated offline guest. Report paths relative to its checkout.
CYCLE_PROBE = """
import json, os, traceback
def probe(example):
    try:
        exec(compile(example, '<example>', 'exec'), {})
    except RecursionError as exc:
        stack = traceback.extract_tb(exc.__traceback__)
        return [[os.path.relpath(f.filename),f.name,f.lineno] for f in stack[-64:]]
    return []
"""


def cycle_edit(frames, read):
    """Decline a cyclic class dispatch when a downstream rewrite recurs on its input."""
    import ast
    import collections
    if not isinstance(frames,list) or not 6<=len(frames)<=160:
        return
    for row in frames:
        if not (isinstance(row,list) and len(row)==3 and isinstance(row[0],str)
                and isinstance(row[1],str) and isinstance(row[2],int)):
            return
    counts = collections.Counter(map(tuple,frames))
    trees = {}
    def enclosing(path, name, line):
        if not re.fullmatch(r'(?:\w+/)*\w+\.py',path) or any(x.startswith('test') for x in path.split('/')):
            return
        if path not in trees:
            source = read(path)
            if not source or len(source)>128000:
                return
            trees[path] = (source,ast.parse(source))
        return next((n for n in ast.walk(trees[path][1]) if isinstance(n,ast.FunctionDef)
                     and n.name==name and n.lineno<=line<=n.end_lineno),None)
    predicates, dispatches = set(), []
    for (path,name,line),count in counts.most_common():
        if count<3:
            continue
        try:
            fn = enclosing(path,name,line)
        except (OSError,ValueError,SyntaxError,RecursionError):
            continue
        if not fn:
            continue
        for branch in ast.walk(fn):
            if not isinstance(branch,ast.If) or not isinstance(branch.test,ast.Attribute):
                continue
            value = branch.test.value
            if not isinstance(value,ast.Name):
                continue
            for stmt in branch.body:
                if (isinstance(stmt,ast.Assign) and stmt.lineno==line and len(stmt.targets)==1
                        and isinstance(stmt.targets[0],ast.Name) and stmt.targets[0].id==value.id
                        and isinstance(stmt.value,ast.Call) and len(stmt.value.args)==1
                        and isinstance(stmt.value.args[0],ast.Name) and stmt.value.args[0].id==value.id):
                    predicates.add(branch.test.attr)
        if len(fn.args.args)!=2 or not any(isinstance(d,ast.Name) and d.id=='classmethod'
                                          for d in fn.decorator_list):
            continue
        returns = [n for n in ast.walk(fn) if isinstance(n,ast.Return)]
        if any(n.value is None for n in returns) and any(
                n.lineno==line and isinstance(n.value,ast.Call) for n in returns):
            dispatches.append((path,line,fn))
    options = set()
    for path,line,fn in dispatches:
        attrs = {n.attr for n in ast.walk(fn) if isinstance(n,ast.Attribute)}
        rows = trees[path][0].splitlines(True)
        row = rows[line-1]
        indent = row[:len(row)-len(row.lstrip())]
        if not row.lstrip().startswith('return ') or len(indent)<=fn.col_offset+4:
            continue
        for attr in predicates & attrs:
            guard = f'{indent}if {fn.args.args[1].arg}.{attr}:\n{indent}    return\n'
            options.add((path,line,''.join(rows[:line-1])+guard+''.join(rows[line-1:])))
    if len(options)==1:
        return options.pop()


def empty_unpack(source, failure, issue):
    """Derive the empty path of a recursive zip transpose from its return expression."""
    import ast
    if not failure or 'unpack' not in issue.lower() or not re.search(r'\bempty\b|\[\s*\]', issue, re.I):
        return
    tree = ast.parse(source)
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef) or not isinstance(fn.body[-1], ast.Return):
            continue
        for idx, stmt in enumerate(fn.body):
            if stmt.lineno != failure or not isinstance(stmt, ast.Assign) or len(stmt.targets)!=1:
                continue
            target, call = stmt.targets[0], stmt.value
            if not (isinstance(target, ast.Tuple) and all(isinstance(x, ast.Name) for x in target.elts)
                    and isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                    and call.func.id == 'zip' and len(call.args)==1 and isinstance(call.args[0], ast.Starred)):
                continue
            comp = call.args[0].value
            if not isinstance(comp, (ast.ListComp, ast.GeneratorExp)) or len(comp.generators)!=1:
                continue
            gen = comp.generators[0]
            if not (isinstance(comp.elt,ast.Call) and isinstance(comp.elt.func,ast.Name) and comp.elt.func.id==fn.name):
                continue
            if gen.ifs or not isinstance(gen.iter, ast.Name) or gen.iter.id not in [a.arg for a in fn.args.args]:
                continue
            names = {n.id for n in target.elts}
            empty = {s.targets[0].id for s in fn.body[:idx] if isinstance(s, ast.Assign)
                     and isinstance(s.targets[0], ast.Name) and isinstance(s.value,ast.List) and not s.value.elts}
            # Keep initialized accumulators, fold lengths to zero, and omit
            # unavailable tails appended from the first child.
            def fold(n):
                if isinstance(n,ast.Name) and n.id in empty:
                    return n
                if isinstance(n,ast.Tuple):
                    return ast.Tuple(elts=[fold(x) for x in n.elts],ctx=ast.Load())
                if (isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='len'
                        and len(n.args)==1 and isinstance(n.args[0],ast.Name) and n.args[0].id in names):
                    return ast.Constant(0)
                if (isinstance(n,ast.BinOp) and isinstance(n.op,ast.Add) and isinstance(n.left,ast.Tuple)
                        and isinstance(n.right,ast.Subscript) and isinstance(n.right.value,ast.Name)
                        and n.right.value.id in names and isinstance(n.right.slice,ast.Constant) and n.right.slice.value==0):
                    return fold(n.left)
                raise ValueError
            try:
                value = fold(fn.body[-1].value)
            except ValueError:
                continue
            if not empty or not any(isinstance(n,ast.Constant) for n in ast.walk(value)):
                continue
            rows = source.splitlines(True)
            indent = rows[failure-1][:stmt.col_offset]
            nl = '\r\n' if rows[failure-1].endswith('\r\n') else '\n'
            rows.insert(failure-1, f'{indent}if hasattr({gen.iter.id}, "__len__") and len({gen.iter.id}) == 0:{nl}{indent}    return {ast.unparse(value)}{nl}')
            return ''.join(rows)


def protocol_consistency(source, directory, line):
    """Detect mismatched key normalization on inherited read and write paths."""
    import ast
    if not directory or directory.resolve()!=directory:
        return
    tree = ast.parse(source)
    classes = [c for c in tree.body if isinstance(c,ast.ClassDef) and c.lineno<=line<=c.end_lineno]
    if len(classes)!=1:
        return
    owner = classes[0]
    rejects, wraps = [], []
    for fn in owner.body:
        if not isinstance(fn,ast.FunctionDef) or len(fn.args.args)!=2:
            continue
        key = fn.args.args[1].arg
        first = next((n for n in fn.body if not isinstance(n,ast.Expr)),None)
        if not isinstance(first,ast.If) or first.orelse or len(first.body)!=1:
            continue
        test = first.test
        if not (isinstance(test,ast.Call) and isinstance(test.func,ast.Name) and test.func.id=='isinstance'
                and len(test.args)==2 and isinstance(test.args[0],ast.Name) and test.args[0].id==key):
            continue
        items = test.args[1].elts if isinstance(test.args[1],ast.Tuple) else test.args[1:]
        if not all(isinstance(x,ast.Name) for x in items):
            continue
        types = {x.id for x in items}
        stmt = first.body[0]
        if isinstance(stmt,ast.Raise) and stmt.lineno==stmt.end_lineno:
            rejects.append((fn.name,key,types,stmt))
        if (isinstance(stmt,ast.Assign) and len(stmt.targets)==1 and isinstance(stmt.targets[0],ast.Name)
                and stmt.targets[0].id==key and isinstance(stmt.value,ast.Tuple) and len(stmt.value.elts)==1
                and isinstance(stmt.value.elts[0],ast.Name) and stmt.value.elts[0].id==key):
            wraps.append((fn.name,key,types,stmt))
    if not rejects or not wraps:
        return
    changes = set()
    for p in sorted(directory.glob('*.py'))[:48]:
        if p.name.startswith(('.','test')) or p.is_symlink() or not p.is_file() or p.stat().st_size>200000:
            continue
        text = p.read_text(errors='replace')
        if owner.name not in text or '__setitem__' not in text:
            continue
        try:
            siblings = ast.parse(text)
        except SyntaxError:
            continue
        derived = {owner.name}
        inherited = {}
        for cls in siblings.body:
            if not isinstance(cls,ast.ClassDef) or not any(isinstance(b,ast.Name) and b.id in derived for b in cls.bases):
                continue
            derived.add(cls.name)
            methods = {}
            for base in cls.bases:
                if isinstance(base,ast.Name):
                    methods.update(inherited.get(base.id,{}))
            for fn in cls.body:
                if not isinstance(fn,ast.FunctionDef) or fn.name not in ('__getitem__','__setitem__') or len(fn.args.args)<2:
                    continue
                receiver,key = [a.arg for a in fn.args.args[:2]]
                calls = sorted((n.lineno,n.func.attr) for n in ast.walk(fn) if isinstance(n,ast.Call)
                         and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name)
                         and n.func.value.id==receiver and len(n.args)==1 and isinstance(n.args[0],ast.Name)
                         and n.args[0].id==key)
                methods[fn.name] = [name for _,name in calls]
            inherited[cls.name] = methods
            read = methods.get('__getitem__',[])
            write = methods.get('__setitem__',[])
            for name,arg,types,stmt in rejects:
                for normalizer,param,accepted,assignment in wraps:
                    if (types<=accepted and arg==param and name in write and name in read
                            and normalizer in read[:read.index(name)] and normalizer not in write):
                        changes.add((stmt.lineno,ast.unparse(assignment)))
    if len(changes)==1:
        index,code = changes.pop()
        rows = source.splitlines(True)
        old = rows[index-1]
        rows[index-1] = old[:len(old)-len(old.lstrip())]+code+old[len(old.rstrip()):]
        return ''.join(rows)


def layout_sites(root,issue,paths=None):
    """Locate layout code by the Unicode characters in the reported output."""
    import unicodedata
    if not re.search(r'\b(middle|inside|overlap|misplaced|alignment)\b',issue,re.I):
        return []
    symbols = {c:unicodedata.name(c,'') for c in issue if ord(c)>127}
    symbols = {c:name for c,name in symbols.items() if name and issue.count(c)>1}
    if not 2<=len(symbols)<=32:
        return []
    words = set(re.findall(r'[a-z]+',issue.splitlines()[0].lower()))
    sites = []
    for p in paths if paths is not None else root.rglob('*.py'):
        rel = p.relative_to(root)
        if p.stem.lower() not in words or any(x.startswith(('.','test')) for x in rel.parts):
            continue
        if p.resolve()!=p or not p.is_file() or p.stat().st_size>128000:
            continue
        text = p.read_text(errors='replace')
        for i,row in enumerate(text.splitlines(),1):
            if ' in ' in row and row.lstrip().startswith('if ') and any(
                    c in row or name in row.upper() for c,name in symbols.items()):
                sites.append((str(rel),i,i))
    return sites


def layout_edit(source, start, issue):
    """Anchor an annotation once per block at the outside edge of a nested delimiter."""
    import ast
    tree = ast.parse(source)
    rows = source.splitlines(True)
    for branch in ast.walk(tree):
        if not isinstance(branch,ast.If) or branch.lineno!=start:
            continue
        test = branch.test
        if not (isinstance(test,ast.Compare) and len(test.ops)==1 and isinstance(test.ops[0],ast.In)
                and isinstance(test.left,ast.Constant) and isinstance(test.left.value,str)
                and isinstance(test.comparators[0],ast.Name)):
            continue
        mark = test.left.value
        var = test.comparators[0].id
        # Require positive and negative examples of the same annotation.
        inside = set(re.findall(re.escape(mark)+r'[ \t]+(\w+)[ \t]+'+re.escape(mark),issue))
        outside = set(re.findall(re.escape(mark)+r'[ \t]+(\w+)[ \t]*$',issue.replace('\r',''),re.M))
        if not inside & outside:
            continue
        previous = next((n for n in ast.walk(tree) if isinstance(n,ast.Assign)
                         and n.end_lineno==start-1 and len(n.targets)==1 and ast.unparse(n.targets[0])==var),None)
        if not previous:
            continue
        call = previous.value
        if not (isinstance(call,ast.Call) and ast.unparse(call.func)==var+'.replace'
                and len(call.args)==2 and isinstance(call.args[1],ast.Constant) and call.args[1].value==''):
            continue
        token = ast.unparse(call.args[0])
        if not isinstance(call.args[0],(ast.Name,ast.Subscript)):
            continue
        choices = []
        cases = [branch]
        while len(cases[-1].orelse)==1 and isinstance(cases[-1].orelse[0],ast.If):
            cases.append(cases[-1].orelse[0])
        for case in cases:
            loop = case.body[0] if len(case.body)==1 and isinstance(case.body[0],ast.For) else None
            body = loop.body if loop else case.body
            if not (len(body)==2 and isinstance(body[0],ast.Assign) and isinstance(body[0].value,ast.Constant)
                    and isinstance(case.test,ast.Compare) and isinstance(case.test.ops[0],ast.In)
                    and ast.unparse(case.test.comparators[0])==var and isinstance(case.test.left,ast.Constant)):
                continue
            marker = case.test.left.value
            if not isinstance(marker,str) or len(marker)!=1 or marker not in issue:
                continue
            action = body[1]
            if loop:
                if not (isinstance(action,ast.If) and len(action.body)==2 and isinstance(action.body[1],ast.Break)):
                    continue
                action = action.body[0]
            if not (isinstance(action,ast.Assign) and ast.unparse(action.targets[0])==var
                    and token in ast.unparse(action.value)):
                continue
            suffix = next((n for n in ast.walk(action.value) if isinstance(n,ast.BinOp)
                           and isinstance(n.op,ast.Add) and ast.unparse(n.right)==token),None)
            if not (suffix and isinstance(suffix.left,ast.BinOp) and isinstance(suffix.left.right,ast.Constant)
                    and isinstance(suffix.left.right.value,str) and suffix.left.right.value.isspace()):
                continue
            sep = repr(suffix.left.right.value)
            if any(x in source for x in ('_layout_rows','_layout_row','_layout_pos')):
                return
            code = [ast.unparse(body[0]),f'_layout_rows = {var}.split("\\n")',
                    'for _layout_pos, _layout_row in enumerate(_layout_rows):',
                    f'    if {marker!r} in _layout_row:',
                    f'        _layout_rows[_layout_pos] = ({marker!r} + {sep} + {token}).join(_layout_row.rsplit({marker!r}, 1))',
                    '        break',f'{var} = "\\n".join(_layout_rows)']
            indent = ' ' * case.body[0].col_offset
            choices.append((case.body[0].lineno-1,case.body[-1].end_lineno,[indent+x+'\n' for x in code]))
        if choices:
            for a,b,lines in reversed(choices):
                rows[a:b] = lines
            return ''.join(rows)


def visitor_edit(source, line):
    """Specialize a component check using a recurring local validation idiom."""
    import ast
    from collections import Counter
    if not line or len(source)>128000:
        return
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return
    # Only reuse positive boolean combinations of properties on one receiver.
    patterns = Counter()
    targets = []
    for node in ast.walk(tree):
        if isinstance(node,ast.FunctionDef) and node.lineno<=line<=node.end_lineno:
            targets.append(node)
        if not isinstance(node,ast.BoolOp) or not isinstance(node.op,ast.Or):
            continue
        if any(not isinstance(x,(ast.BoolOp,ast.And,ast.Or,ast.Attribute,ast.Name,ast.Load))
               for x in ast.walk(node)):
            continue
        attrs = [x for x in ast.walk(node) if isinstance(x,ast.Attribute)]
        if not attrs or not all(isinstance(x.value,ast.Name) for x in attrs):
            continue
        names = {x.value.id for x in attrs}
        if len(names)==1 and len(attrs)==sum(isinstance(x,ast.Name) for x in ast.walk(node)):
            patterns[ast.unparse(node),names.pop(),frozenset(x.attr for x in attrs)] += 1
    if len(targets)!=1:
        return
    candidates = set()
    for block in ast.walk(targets[0]):
        body = getattr(block,'body',None)
        if not isinstance(body,list):
            continue
        for assignment,branch in zip(body,body[1:]):
            if not (isinstance(assignment,ast.Assign) and len(assignment.targets)==1
                    and isinstance(assignment.targets[0],ast.Tuple) and isinstance(assignment.value,ast.Call)
                    and len(assignment.value.args)==1 and isinstance(assignment.value.args[0],ast.Name)
                    and isinstance(branch,ast.If) and isinstance(branch.test,ast.BoolOp)
                    and isinstance(branch.test.op,ast.And)):
                continue
            parts = {t.id for t in assignment.targets[0].elts if isinstance(t,ast.Name)}
            arg = assignment.value.args[0].id
            excluded = {t.operand.attr for t in branch.test.values if isinstance(t,ast.UnaryOp)
                        and isinstance(t.op,ast.Not) and isinstance(t.operand,ast.Attribute)
                        and isinstance(t.operand.value,ast.Name) and t.operand.value.id==arg}
            for term in branch.test.values:
                if not (isinstance(term,ast.Attribute) and isinstance(term.value,ast.Name)
                        and term.value.id in parts and term.lineno==term.end_lineno):
                    continue
                for (expr,name,attrs),count in patterns.items():
                    if count<2 or not excluded.intersection(attrs) or term.attr in attrs:
                        continue
                    predicate = ast.parse(expr,mode='eval')
                    for n in ast.walk(predicate):
                        if isinstance(n,ast.Name):
                            n.id = term.value.id
                    if len(branch.body)!=1 or not isinstance(branch.body[0],ast.Return):
                        continue
                    call = branch.body[0].value
                    if not (isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute)
                            and isinstance(call.func.value,ast.Name) and len(call.args)>1):
                        continue
                    candidates.add((term.lineno,term.col_offset,term.end_col_offset,ast.unparse(predicate),
                                    call.func.attr,call.func.value.id))
    if len(candidates)!=1:
        return
    i,a,b,expr,helper,receiver = candidates.pop()
    # A formatter should dispatch structured children through the same visitor
    # it already uses for another input, before converting the result to text.
    siblings = [n for cls in tree.body if isinstance(cls,ast.ClassDef) and targets[0] in cls.body
                for n in cls.body if isinstance(n,ast.FunctionDef) and n.name==helper]
    if len(siblings)!=1:
        return
    fn = siblings[0]
    args = {p.arg for p in fn.args.args[1:]}
    visitors = {ast.unparse(n.func) for n in ast.walk(fn) if isinstance(n,ast.Call)
                and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name)
                and n.func.value.id==receiver and len(n.args)==1 and isinstance(n.args[0],ast.Name)
                and n.args[0].id in args and not n.keywords}
    conversions = [n.args[0] for n in ast.walk(fn) if isinstance(n,ast.Call)
                   and isinstance(n.func,ast.Name) and n.func.id=='str' and len(n.args)==1
                   and isinstance(n.args[0],ast.Subscript) and isinstance(n.args[0].value,ast.Attribute)
                   and isinstance(n.args[0].value.value,ast.Name) and n.args[0].value.value.id in args]
    if len(visitors)!=1 or len(conversions)!=1:
        return
    child = conversions[0]
    if child.lineno!=child.end_lineno or child.lineno==i:
        return
    rows = source.splitlines(True)
    row = rows[i-1].encode()
    rows[i-1] = (row[:a]+f'({expr})'.encode()+row[b:]).decode()
    j = child.lineno-1
    row = rows[j].encode()
    wrapped = f'{visitors.pop()}({ast.unparse(child)})'.encode()
    rows[j] = (row[:child.col_offset]+wrapped+row[child.end_col_offset:]).decode()
    return ''.join(rows)


def grouping_operator(issue):
    """Infer a missing right-hand grouping from two quoted expressions."""
    import ast
    if not re.search(r'(?i)\bexpected\b',issue):
        return
    samples = re.findall(r'(?<!`)`([^`\r\n]{3,400})`(?!`)',issue)
    for before,after in zip(samples,samples[1:]):
        if len(after)!=len(before)+2 or re.sub(r'[()]','',before)!=re.sub(r'[()]','',after):
            continue
        try:
            old,new = [ast.parse(t,mode='eval').body for t in (before,after)]
        except (ValueError,SyntaxError,RecursionError):
            continue
        if not (isinstance(new,ast.BinOp) and isinstance(new.right,ast.BinOp)
                and type(new.op)==type(new.right.op) and ast.dump(old)!=ast.dump(new)):
            continue
        pos = new.right.col_offset
        end = new.right.end_col_offset
        data = after.encode()
        if data[pos-1:pos]==b'(' and data[end:end+1]==b')' and data[:pos-1]+data[pos:end]+data[end+1:]==before.encode():
            return ast.unparse(ast.BinOp(ast.Name('a'),new.op,ast.Name('b'))).split()[1]


def grouped_branch(source, op):
    """Find a singleton output shortcut whose fallback already groups operands."""
    import ast
    if not op or op+'(' not in source or len(source)>128000:
        return
    tree = ast.parse(source)
    options = []
    for n in ast.walk(tree):
        if not (isinstance(n,ast.If) and len(n.body)==len(n.orelse)==1
                and isinstance(n.body[0],ast.Return) and isinstance(n.orelse[0],ast.Return)
                and isinstance(n.test,ast.Compare) and len(n.test.ops)==1 and isinstance(n.test.ops[0],ast.Eq)
                and isinstance(n.test.left,ast.Call) and ast.unparse(n.test.left.func)=='len'
                and isinstance(n.test.comparators[0],ast.Constant) and n.test.comparators[0].value==1
                and n.test.lineno==n.test.end_lineno):
            continue
        simple,grouped = n.body[0].value,n.orelse[0].value
        if not (isinstance(simple,ast.BinOp) and isinstance(simple.op,ast.Add)
                and isinstance(simple.left,ast.BinOp) and isinstance(simple.left.op,ast.Add)
                and isinstance(simple.left.right,ast.Constant) and simple.left.right.value==op
                and isinstance(simple.right,ast.Subscript) and isinstance(simple.right.value,ast.Name)
                and isinstance(simple.right.slice,ast.Constant) and simple.right.slice.value==0
                and isinstance(grouped,ast.BinOp) and isinstance(grouped.op,ast.Add)
                and ast.dump(simple.left.left)==ast.dump(grouped.left)):
            continue
        if not any(isinstance(x,ast.Constant) and isinstance(x.value,str)
                   and x.value.startswith(op+'(') and x.value.endswith(')') for x in ast.walk(grouped.right)):
            continue
        if not any(isinstance(x,ast.Name) and x.id==simple.right.value.id for x in ast.walk(grouped.right)):
            continue
        options.append((n.test.lineno,n.test.end_col_offset,ast.unparse(simple.right)))
    if len(options)==1:
        line,offset,value = options.pop()
        rows = source.splitlines(True)
        row = rows[line-1].encode()
        rows[line-1] = (row[:offset]+f' and {op!r} not in {value}'.encode()+row[offset:]).decode()
        return line,''.join(rows)


def grouping_sites(root,issue,paths=None):
    import ast
    op = grouping_operator(issue)
    if not op:
        return []
    sites = []
    owners = {}
    for p in paths if paths is not None else root.rglob('*.py'):
        rel = p.relative_to(root)
        if any(x.startswith(('.', 'test')) or x in ('examples','doc','venv','build','vendor') for x in rel.parts):
            continue
        try:
            if p.is_symlink() or not p.is_file() or p.stat().st_size>128000 or p.resolve()!=p:
                continue
            text = p.read_text()
            if op+'(' not in text or 'len(' not in text:
                continue
            if repr(op) not in text and '"'+op+'"' not in text:
                continue
            match = grouped_branch(text,op)
            if match:
                site = (str(rel),match[0],match[0])
                sites.append(site)
                for cls in ast.parse(text).body:
                    if isinstance(cls,ast.ClassDef) and cls.lineno<=match[0]<=cls.end_lineno:
                        owners[site] = cls.name,{b.id for b in cls.bases if isinstance(b,ast.Name)}
        except (OSError,ValueError,SyntaxError,RecursionError):
            continue
    # A shared implementation and its specialized overrides can both contain
    # the shortcut. Prefer the common base unless the request names a subtype.
    if len(sites)>1 and len(owners)==len(sites):
        named = [s for s,(name,_) in owners.items() if name in issue]
        if len(named)==1:
            return named
        bases = [s for s,(name,_) in owners.items() if all(
            t==s or name in parents for t,(_,parents) in owners.items())]
        if len(bases)==1:
            return bases
    return sites


def evidence_line(lines, issue, start=1, end=None):
    """Locate executable evidence in a selected region, ignoring example comments."""
    # Use literal diagnostics and calls, never interpret the report as a pattern.
    hints = set(re.findall(r"(?:Error|Exception|Warning): ([^\n]{8,150})", issue))
    calls = set(re.findall(r"\b([A-Za-z_]\w{2,})\(", issue))
    names = set(re.findall(r"`([A-Za-z_]\w{2,})`", issue)) | calls
    if not hints and not names:
        return
    best = 0
    found = None
    for n in range(start, min(end or len(lines),len(lines))+1):
        row = lines[n-1].strip()
        if not row or row.startswith(('#','"""',"'''")):
            continue
        score = 12 * any(h in row for h in hints)
        if names:
            score += len(names.intersection(re.findall(r'\w+',row)))
            match = re.match(r'(?:async )?def (\w+)\(',row)
            if match and match[1] in names:
                score += 4
        if score > best:
            best,found = score,n
    return found
