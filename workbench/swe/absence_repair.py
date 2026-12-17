"""Recover from an unrelated first edit using missing-value contracts in source."""
import ast
import json
import re
from pathlib import Path

from focus import sources
from locate import source_candidates, score

def rewrite(source, line, before, after):
    lines = source.splitlines(True)
    if lines[line-1].count(before) == 1:
        lines[line-1] = lines[line-1].replace(before, after)
        return ''.join(lines)


def guards(tree, source, words):
    for cls in tree.body:
        if not isinstance(cls, ast.ClassDef):
            continue
        defaults = {ast.unparse(t) for n in ast.walk(cls) if isinstance(n, ast.Assign)
                    and ast.unparse(n.value) == 'None' for t in n.targets}
        for branch in ast.walk(cls):
            if not isinstance(branch, ast.If) or not branch.orelse:
                continue
            test = ast.unparse(branch.test)
            if 'empty' in words and test.startswith('not self.'):
                attr = test[4:]
                if attr in defaults and attr[5:].lower() in words and any(
                    f'in {attr}' in ast.unparse(n) for n in branch.orelse
                ):
                    yield 'guard', f'{attr} defaults to None. Empty still supports membership.', rewrite(
                        source, branch.lineno, test, attr+' is None')
            match = re.fullmatch(r'self\.(\w+) is None and (\w+) is not None', test)
            if not match or match[1].lower() not in words:
                continue
            field, other = match.groups()
            alt = branch.orelse[0]
            check = other+' is None'
            if not isinstance(alt, ast.If) or ast.unparse(alt.test) != check:
                continue
            left, right = 'self.'+field, other+'.'+field
            copy = ast.unparse(branch.body[0])
            if (len(branch.body) == len(alt.body) == 1 and copy.startswith('return ')
                    and right in copy and copy.replace(right,left) == ast.unparse(alt.body[0])
                    and any(left in ast.unparse(n) and right in ast.unparse(n) for n in alt.orelse)):
                yield 'guard', f'Both inputs feed a merge. A present {other} can still lack {field}. Mirror the first guard.', rewrite(
                    source, alt.lineno, check, check+' or '+right+' is None')


def counts(tree, source, words):
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef) or fn.name.lower() not in words:
            continue
        body = ast.unparse(fn)
        counter = re.search(r'return \(sum\((\w+)\.values\(\)\), dict\(\1\)\)',body)
        if not counter or counter[1]+' = Counter()' not in body:
            continue
        updates = [s for s in ast.walk(fn) if isinstance(s,ast.AugAssign)
                   and isinstance(s.op,ast.Add) and isinstance(s.target,ast.Subscript)
                   and ast.unparse(s.target.value)==counter[1] and isinstance(s.value,ast.Name)]
        if not updates or len({s.value.id for s in updates}) != 1:
            continue
        name = updates[0].value.id
        lines = source.splitlines(True)
        for s in ast.walk(fn):
            if isinstance(s,ast.Return) and isinstance(s.value,ast.Tuple) and len(s.value.elts)==2:
                val, mapping = s.value.elts
                if (ast.unparse(val)==name and isinstance(mapping,ast.Dict)
                        and [ast.unparse(v) for v in mapping.values]==[name]):
                    old = ast.get_source_segment(source,s)
                    if s.lineno == s.end_lineno:
                        lines[s.lineno-1] = lines[s.lineno-1].replace(old,old+f' if {name} else {{}}')
        for s in reversed(sorted(updates,key=lambda n:n.lineno)):
            if s.lineno != s.end_lineno or not lines[s.lineno-1].lstrip().startswith(counter[1]+'['):
                break
            lines[s.lineno-1] = ' '*s.col_offset+f'if {name}:\n    '+lines[s.lineno-1]
        else:
            yield 'siblings', 'Zero increments insert keys. Keep the sparse result consistent across accumulation and shortcut paths.', ''.join(lines)


def candidates(root, issue):
    words = set(re.findall(r'\w+',issue.lower()))
    sparse = 'zero' in words and bool(words & {'dictionary','dict','counter'}) and 'empty' in words
    labels = 'label' in words and re.search(r'non.labelable|no labelable',issue,re.I)
    targets, hooks, hits = [], {}, []
    names = set(re.findall(r'\b[A-Z]\w+', issue))
    for path in sources(root):
        source = path.read_text(errors='replace')
        if '\ufffd' in source:
            continue
        guard = ('None' in source and (' is not None' in source or 'not self.' in source)
                 and any(w.lower() in words for w in re.findall(r'self\.(\w+)',source)))
        count = sparse and 'Counter(' in source
        hook = labels and ('id_for_label' in source or any('class '+n+'(' in source for n in names))
        if not (guard or count or hook):
            continue
        try:
            tree = ast.parse(source)
        except (SyntaxError,ValueError):
            continue
        for rule, enabled in [(guards,guard),(counts,count)]:
            if enabled:
                hits.extend((path,k,r,e) for k,r,e in rule(tree,source,words) if e and e!=source)
        if hook:
            for cls in tree.body:
                if not isinstance(cls,ast.ClassDef):
                    continue
                methods = {m.name:m for m in cls.body if isinstance(m,ast.FunctionDef)}
                fn = methods.get('id_for_label')
                if fn and re.search(r'return None if no ID', ast.get_docstring(fn) or '', re.I) and len(fn.args.args)==2:
                    hooks[cls.name] = fn
                if cls.name in names and not fn and len(cls.bases)==1:
                    targets.append((path,source,cls,ast.unparse(cls.bases[0]).split('.')[-1]))
    for path,source,cls,base in targets:
        if base in hooks:
            fn = hooks[base]
            lines = source.splitlines(True)
            pad = ' '*cls.body[0].col_offset
            lines.insert(cls.end_lineno, f"\n{pad}def {fn.name}({ast.unparse(fn.args)}):\n{pad}    return None\n")
            hits.append((path,'protocol',f'{cls.name} has no label target. Override the inherited {base}.{fn.name} hook.', ''.join(lines)))
    if not hits:
        return []
    tree = json.loads(Path(__file__).with_name('router.json').read_text())
    ranks = {}
    for path in {h[0] for h in hits}:
        lines = path.read_text().splitlines()
        blocks = source_candidates(issue,[(path.relative_to(root),lines)])
        for p,kind,reason,edit in hits:
            if p == path:
                line = next((i for i,(a,b) in enumerate(zip(lines,edit.splitlines()),1) if a!=b),len(lines))
                ranks[p,edit] = max((score(tree,f) for (_,a,b),f in blocks.items() if a<=line<=b),default=0)
    return [(p,k,r+f' Local rank score {ranks[p,e]:.3f}.',e) for p,k,r,e in hits if ranks[p,e]==max(ranks.values())]
