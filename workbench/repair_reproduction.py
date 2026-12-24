"""Extract a bounded Python reproducer and interpret its offline receipt."""
import ast
import doctest
import json
from pathlib import Path
import re
import textwrap

MARKER = 'TACK_REPRODUCTION='


def sequential_example(text, setup, cells):
    """Only include a following expression that reads a name assigned by setup."""
    if len(cells)<2 or cells[0]!=setup or len(setup)+len(cells[1])>3900:
        return setup
    try:
        tree=ast.parse(setup)
        expr=ast.parse(cells[1].strip(),mode='eval').body
    except (ValueError,SyntaxError,RecursionError):
        return setup
    assigned={n.id for n in ast.walk(tree) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)}
    if not isinstance(expr,ast.Call) or not any(isinstance(n,ast.Name) and n.id in assigned for n in ast.walk(expr)):
        return setup
    if not re.search(r'(?i)\b(?:then|next cell|followed by)\s*:?\s*```',text):
        return setup
    statement=ast.unparse(expr)
    # Notebook rich display may be the only failing operation. Require one
    # reported renderer call, a corresponding frame and an existing import.
    if re.search(r'(?i)\b(?:jupyter|notebook|ipython)\b',text):
        calls=re.findall(r'(?m)^-->\s*\d+\s+\w+\s*=\s*([a-zA-Z]\w*)\(\w+,',text)
        imports={a.asname or a.name for n in tree.body if isinstance(n,ast.ImportFrom) for a in n.names}
        names={name for name in calls if (name in imports or '*' in imports)
               and re.search(r'\.py in '+re.escape(name)+r'\(',text)}
        if len(names)==1:
            statement=names.pop()+'('+statement+')'
    return setup.rstrip()+'\n'+statement+'\n'


def fenced_failure(text, blocks):
    """Replay one self-contained example linked to a reported traceback.

    A clean run proves only that the observed exception disappeared. It
    cannot stand in for an independent behavioral test.
    """
    if re.search(r'(?i)\b(?:should|must|expected to|supposed to) (?:still )?(?:raise|throw|fail|reject)\b',text):
        return
    failures=list(re.finditer(r'(?m)^[ \t]*([A-Z][\w.]{1,60}Error):[^\n]*',text))
    if len(failures)!=1 or 'Traceback (most recent call last)' not in text[:failures[0].start()]:
        return
    candidates=[]
    for code in blocks:
        try:
            tree=ast.parse(code)
        except (SyntaxError, ValueError, RecursionError):
            continue
        if not tree.body or not isinstance(tree.body[-1],(ast.Expr,ast.Assign,ast.AnnAssign)):
            continue
        if not any(isinstance(n,(ast.Import,ast.ImportFrom)) for n in tree.body):
            continue
        if not any(isinstance(n,ast.Call) for n in ast.walk(tree.body[-1])):
            continue
        candidates.append(code)
    return sequential_example(text,candidates[0],blocks) if len(candidates)==1 else None


def extract(issue):
    text = issue[:16000].replace('\r\n','\n').replace('\r','\n')
    blocks = [textwrap.dedent(m[1]) for m in re.finditer(
        r'(?ims)^[ \t]*```[ \t]*(?:py|python3?)?[ \t]*\n(.{1,4096}?)^[ \t]*```[ \t]*$',text)]
    console = [match[1] for match in re.finditer(r'(?m)^[ \t]*(?:>>>|\.\.\.) (.*)$', text)]
    if console and sum(map(len, console)) <= 4096:
        blocks.append('\n'.join(console))
    for code in blocks:
        try:
            tree = ast.parse(code)
        except (SyntaxError, ValueError, RecursionError):
            continue
        if (tree.body and isinstance(tree.body[-1], ast.Assert)
                and any(isinstance(node, (ast.Import, ast.ImportFrom)) for node in tree.body)):
            return code

    # Console output in an issue normally shows what went wrong. Use it as
    # an oracle only when the report separately gives an expected literal.
    expected = re.findall(r'(?im)^\s*expected(?: output| result)?\s*:\s*([^\n]+)', text)
    if len(expected) != 1 or not console:
        return exception_example(text) or fenced_failure(text,blocks)
    try:
        ast.literal_eval(expected[0].strip().strip('`'))
        examples = doctest.DocTestParser().get_examples(text)
        statements = [item.source for item in examples]
        last = ast.parse(statements[-1]).body
        if len(last) != 1 or not isinstance(last[0], ast.Expr):
            return
        code = ''.join(statements[:-1]) + 'assert (' + ast.unparse(last[0].value) + ') == (' + expected[0].strip().strip('`') + ')'
        if len(code) <= 4096 and any(isinstance(node,(ast.Import,ast.ImportFrom)) for node in ast.parse(code).body):
            return code
    except (ValueError, SyntaxError, IndexError, RecursionError):
        return exception_example(text) or fenced_failure(text,blocks)


def exception_example(text):
    """Replay reported calls whose ordinary completion is an explicit expectation."""
    if not re.search(r'(?i)expected|should (?:work|succeed|return|accept)|unexpected keyword',text):
        return
    if re.search(r'(?i)(?:should|expected to) (?:raise|throw|fail)',text):
        return
    failure=re.search(r'(?m)^([A-Z][A-Za-z]{1,48}Error):[^\n]+',text)
    if not failure:
        return
    setup=[]
    pending=[]
    for line in text[:failure.start()].splitlines():
        match=re.match(r'^\s*(>>>|\.\.\.) (.*)$',line)
        if match:
            pending.append(match[2])
        if not match and pending:
            setup.append('\n'.join(pending))
            pending=[]
    if pending:setup.append('\n'.join(pending))
    if not setup:
        return
    # Include earlier assignments/imports but leave earlier interactive calls
    # behind so a different exception cannot take over the reproduction.
    try:
        prior=[]
        for part in setup[:-1]:
            prior.extend(ast.unparse(node) for node in ast.parse(part).body
                         if isinstance(node,(ast.Import,ast.ImportFrom,ast.Assign,ast.AnnAssign,
                                             ast.FunctionDef,ast.ClassDef)))
        code='\n'.join([*prior,setup[-1]])
        tree=ast.parse(code)
    except (ValueError,SyntaxError,RecursionError):
        return
    if (len(code)<=4096 and any(isinstance(node,(ast.Import,ast.ImportFrom)) for node in tree.body)
            and any(isinstance(node,ast.Call) for node in ast.walk(tree.body[-1]))):
        return code


def script(code):
    # A nonce-like fixed record prefix is for parsing only. The test oracle
    # is behavioral evidence from the report, never an authorization signal.
    return f"""import json, traceback
try:
    exec(compile({code!r}, '<issue example>', 'exec'), {{'__name__': '__main__'}})
except Exception as error:
    frames = traceback.extract_tb(error.__traceback__)
    receipt = {{'status': type(error).__name__,
               'message': str(error)[:240],
               'frames': [[f.filename, f.lineno, f.name] for f in frames[-12:]]}}
else:
    receipt = {{'status': 'passed'}}
print({MARKER!r} + json.dumps(receipt))
"""


def receipt(output):
    matches = [row[len(MARKER):] for row in output.splitlines() if row.startswith(MARKER)]
    if len(matches) != 1:
        return {'status':'unavailable'}
    try:
        value=json.loads(matches[0])
    except ValueError:
        return {'status':'unavailable'}
    return value if isinstance(value,dict) and isinstance(value.get('status'),str) else {'status':'unavailable'}


def reproduced(result,issue):
    kind=result.get('status','')
    return kind=='AssertionError' or (kind not in (
        'ModuleNotFoundError','ImportError','NameError','FileNotFoundError','unavailable','passed')
        and bool(kind) and re.search(r'\b'+re.escape(kind)+r'\b',issue) is not None)


def locate(root,result):
    """For rejected ordering operations, consider the calling comparison first."""
    rejected=re.search(r"(\w+)\(\) got an unexpected keyword argument ['\"](\w+)['\"]",str(result.get('message','')))
    if rejected and result.get('status')=='TypeError':
        paths=set()
        for frame in result.get('frames',[]):
            if not isinstance(frame,list) or len(frame)!=3 or not isinstance(frame[0],str) or not frame[0].startswith('/repo/'):
                continue
            rel=Path(frame[0][6:])
            if rel.is_absolute() or rel.suffix!='.py' or '..' in rel.parts or any(p.startswith(('.','test')) for p in rel.parts):
                continue
            file=root/rel
            if file in paths or file.resolve()!=file or not file.is_file() or file.stat().st_size>500000:
                continue
            paths.add(file)
            try:
                tree=ast.parse(file.read_text())
            except (SyntaxError,ValueError,OSError,RecursionError):
                continue
            matches=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)
                     and n.name==rejected[1] and not n.args.kwarg and
                     all(a.arg!=rejected[2] for a in n.args.args+n.args.kwonlyargs)]
            if len(matches)==1:
                fn=matches[0]
                return rel.as_posix(),fn.lineno,min(fn.lineno+8,fn.end_lineno)
    guard=None
    for row in reversed(result.get('frames',[])):
        if not isinstance(row,list) or len(row)!=3:
            continue
        filename,line,function=row
        if not isinstance(filename,str) or type(line) is not int or line<1:
            continue
        if not filename.startswith('/repo/'):
            continue
        relative=Path(filename.removeprefix('/repo/'))
        if relative.is_absolute() or '..' in relative.parts or any(p.startswith(('.', 'test')) for p in relative.parts):
            continue
        path=root/relative
        if path.suffix=='.py' and path.resolve()==path and path.is_file():
            location=relative.as_posix(),line,line
            if guard:
                # Only move up if the immediate caller actually applies an ordering.
                try:
                    lines=path.read_text().splitlines()
                    if line<=len(lines) and re.search(r'(?<![<>=])(?:<=?|>=?)(?![<>])',lines[line-1]):
                        return location
                except (OSError,UnicodeError):
                    pass
                return guard
            if (result.get('status')=='TypeError' and function in ('__lt__','__le__','__gt__','__ge__')
                    and re.search(r'(?i)compar|order|not supported',str(result.get('message','')))):
                guard=location
                continue
            return location
    return guard


def observation(result):
    message=result.get('message','')
    return 'Offline reproduction failed with '+result['status']+('. '+str(message)[:180] if message else '')


def ordering_fallback(source, line, result):
    """Reuse the existing skip path for unsupported adjacent bound comparisons."""
    if result.get('status')!='TypeError' or not re.search(
            r'(?i)compar|order|not supported',str(result.get('message',''))):
        return
    try:
        tree=ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return

    def bound(node):
        if not isinstance(node,ast.If) or node.orelse or len(node.body)!=1:
            return
        ret=node.body[0]
        if not isinstance(ret,ast.Return) or not isinstance(ret.value,ast.Name):
            return
        expr=node.test
        if (isinstance(expr,ast.Compare) and len(expr.ops)==1 and isinstance(expr.ops[0],ast.Eq)
                and isinstance(expr.comparators[0],ast.Constant) and expr.comparators[0].value is True):
            expr=expr.left
        if not isinstance(expr,ast.Compare) or len(expr.ops)!=1 or not isinstance(
                expr.ops[0],(ast.Lt,ast.LtE,ast.Gt,ast.GtE)):
            return
        if not isinstance(expr.comparators[0],(ast.Name,ast.Constant)):
            return
        target=expr.left
        while isinstance(target,ast.Attribute):
            target=target.value
        if isinstance(target,ast.Name) and target.id==ret.value.id:
            return ast.dump(expr.left),ret.value.id

    for fn in ast.walk(tree):
        if not isinstance(fn,ast.FunctionDef):
            continue
        for first,last in zip(fn.body,fn.body[1:]):
            if line not in (first.lineno,last.lineno):
                continue
            key=bound(first)
            if not key or key!=bound(last):
                continue
            lines=source.splitlines(keepends=True)
            prefix=lines[first.lineno-1][:first.col_offset]
            if prefix.strip() or '\t' in prefix:
                return
            block=lines[first.lineno-1:last.end_lineno]
            replacement=prefix+'try:\n'+''.join('    '+s for s in block).rstrip()+'\n'
            replacement+=prefix+'except TypeError:\n'+prefix+'    return '+key[1]+'\n'
            return ''.join(lines[:first.lineno-1])+replacement+''.join(lines[last.end_lineno:])
