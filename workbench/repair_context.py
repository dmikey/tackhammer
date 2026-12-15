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
