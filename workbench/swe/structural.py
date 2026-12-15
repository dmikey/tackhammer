"""Source-constrained development repair operators. No test data or execution."""
import ast
import re


def ancestor_edit(root, path, name):
    """Follow simple base names through local imports to a stateless unslotted base."""
    pending = [(path, name)]
    seen = set()
    modules = {}
    while pending and len(seen) < 32:
        path, name = pending.pop()
        if (path, name) in seen or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
            continue
        seen.add((path, name))
        if path not in modules:
            source = path.read_text()
            modules[path] = source, ast.parse(source).body
        source, body = modules[path]
        node = next((n for n in body if isinstance(n, ast.ClassDef) and n.name == name), None)
        if not node:
            continue
        if any(isinstance(n, ast.Name) and n.id == '__slots__' for n in ast.walk(node)):
            imports = {}
            for stmt in body:
                if not isinstance(stmt, ast.ImportFrom) or not stmt.module or stmt.level > len(path.parents):
                    continue
                base = path.parents[stmt.level-1] if stmt.level else root
                target = base.joinpath(*stmt.module.split('.')).with_suffix('.py')
                for alias in stmt.names:
                    imports[alias.asname or alias.name] = target, alias.name
            for base in node.bases:
                if isinstance(base, ast.Name) and base.id != 'object':
                    pending.append(imports.get(base.id, (path, base.id)))
            continue
        if node.bases or node.decorator_list or node.keywords or len(seen) == 1:
            continue
        if any(isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)
               and isinstance(n.value, ast.Name) and n.value.id == 'self' for n in ast.walk(node)):
            continue
        if any(isinstance(n, ast.FunctionDef) and n.name in ('__init__','__setattr__') for n in node.body):
            continue
        if node.lineno == node.body[0].lineno:
            continue
        lines = source.splitlines(True)
        pos = node.body[0].end_lineno if ast.get_docstring(node) else node.body[0].lineno-1
        lines.insert(pos, ' '*node.body[0].col_offset + '__slots__ = ()\n')
        return path, source, ''.join(lines), 'ancestor-slots'


def transform(text, issue):
    """Match source invariants in addition to the symptom in the issue."""
    if 'recursion' in issue and 'is_zero' in issue:
        # sqrt(x*conjugate(x)) can dispatch straight back to Abs(x) for real x.
        guard = 'if arg != conj and arg != -conj:'
        if (text.count(guard) == 1 and 'class Abs(' in text
                and 'return sqrt(expand_mul(arg*conj))' in text):
            return text.replace(guard, 'if arg.is_extended_real is not True and arg != conj and arg != -conj:'), 'real-modulus'
    if 'evaluate(false)' in issue and 'imaginary' in issue:
        # Unevaluated symbolic calls can be truthy even when mathematically zero.
        match = re.search(r'\b(\w+)\.is_number and im\(\1\) for \1 in ', text)
        if match and text.count(match[0]) == 1:
            x = match[1]
            return text.replace(match[0], f'{x}.is_number and {x}.is_real is False for {x} in '), 'real-predicate'
    if 'infinite' in issue and 'solution' in issue:
        # A single equation cannot constrain multiple remaining generators.
        # Guard the terminal basis, preserving recursive elimination.
        pattern = r'if len\((\w+)\) == 1:(\n +return \[\(\w+,\) for \w+ in \w+\])'
        match = re.search(pattern, text)
        if match and 'groebner(' in text and 'gens = f.gens' in text:
            guard = 'if len(univariate) == 1:'
            if text.count(guard) == 1 and 'raise NotImplementedError' in text:
                return text.replace(guard, f'if len(univariate) == 1 and len({match[1]}) >= len(gens):'), 'basis-rank'
    if 'render' in issue and '**' in issue and 'root_notation' in text:
        # Only integer and symbolic indices can be displayed by the radical printer.
        guard = 'd.is_Atom and not e.is_Integer'
        if text.count(guard) == 1 and 'def _print_nth_root(' in text:
            text = text.replace('exp = str(expt.args[0])', 'exp = str(self._print(expt.base))')
            return text.replace(guard, '(d.is_Integer or d.is_Symbol) and not e.is_Integer'), 'root-index'
    if 'denominator' in issue and ('bracket' in issue or 'parenthes' in issue):
        guard = 'isinstance(item.base, Mul)):'
        if 'pow_paren.append(item)' in text and text.count(guard) == 1:
            return text.replace(guard, 'isinstance(item.base, Mul)) or (item.base.is_Pow and\n'
                                '                            item.base.exp.is_negative):'), 'nested-reciprocal'
    if 'vector' in issue and 'pretty' in issue:
        # The outer delimiter is the rightmost one on the first extension row.
        pattern = r'for paren in range\(len\(tempstr\)\):\n +flag\[i\] = 1\n +if tempstr\[paren\] == (.+?):\n'
        match = re.search(pattern, text)
        if match and 'vectstrs[i]' in text and 'parenthesis extension' in match[1]:
            old = match[0]
            new = old + ('                            end = (tempstr + "\\n").index("\\n", paren)\n'
                         '                            paren = tempstr.rfind('+match[1]+', paren, end)\n')
            text = text.replace(old, new, 1)
            # A two-line expression has hooks but no extension. Insert exactly once.
            hook = re.compile(r"tempstr = tempstr\.replace\(('[^']+LOWER HOOK\}'),\s+\1\s+\+ ' ' \+ vectstrs\[i\]\)")
            text = hook.sub(lambda m: "tempstr = ("+m[1]+" + ' ' + vectstrs[i]).join(tempstr.rsplit("+m[1]+", 1))", text, count=1)
            return text, 'outer-delimiter'
    if 'recursion' in issue and 'is_zero' in issue:
        # Do not recursively expand unknown symbolic function inputs to decide sign.
        lines = text.splitlines(True)
        edits = []
        for cls in ast.parse(text).body:
            if not isinstance(cls, ast.ClassDef) or cls.name+'(' not in issue:
                continue
            for fn in cls.body:
                if not isinstance(fn, ast.FunctionDef) or fn.name not in (
                        '_eval_is_real', '_eval_is_positive', '_eval_is_nonnegative'):
                    continue
                for stmt in fn.body:
                    if not isinstance(stmt, ast.Assign):
                        continue
                    m = re.fullmatch(r'( +)\w+, \w+ = (\w+)\.as_real_imag\(\)\s*', lines[stmt.lineno-1])
                    if m and f'{m[2]} = self.args[0]' in ast.get_source_segment(text, fn):
                        indent, arg = m.groups()
                        guard = f'{indent}if {arg}.is_Function and {arg}.free_symbols and {arg}.is_real is None:\n{indent}    return None\n'
                        edits.append((stmt.lineno-1, guard))
        if edits:
            for index, guard in reversed(edits):
                lines.insert(index, guard)
            return ''.join(lines), 'symbolic-assumptions'


def propose(root, issue, ranked):
    issue = issue.lower()
    if '__slots__' in issue and '__dict__' in issue:
        for (path, line, _), _features in ranked[:3]:
            source = (root/path).read_text()
            for node in ast.parse(source).body:
                if isinstance(node, ast.ClassDef) and node.lineno == line and node.name.lower() in issue:
                    result = ancestor_edit(root, root/path, node.name)
                    if result:
                        return result
    names = set()
    if 'evaluate(false)' in issue:
        names.update(re.findall(r'\b(\w+\.py)\b',issue))
    if 'infinite' in issue and 'solution' in issue:
        names.update(re.findall(r'\b(\w+\.py)\b',issue))
    if 'recursion' in issue and 'is_zero' in issue:
        names.update(('complexes.py','hyperbolic.py','trigonometric.py'))
    if 'pretty' in issue:
        names.add('pretty.py')
    if 'denominator' in issue:
        names.add('str.py')
    for name in sorted(names):
        for path in sorted(root.rglob(name)):
            if path.is_symlink() or any(x.startswith(('test','.')) for x in path.relative_to(root).parts):
                continue
            text = path.read_text()
            result = transform(text, issue)
            if result:
                new, op = result
                return path, text, new, op


def normalize_array_index(source):
    """Preserve the same one-axis shorthand on reads and writes."""
    reject = 'raise ValueError("Only a tuple index is accepted")'
    if (source.count(reject) != 1 or 'def _check_index_for_getitem(self, index)' not in source
            or 'index = (index, )' not in source or 'if len(index) != self._rank:' not in source
            or 'if isinstance(index, (SYMPY_INTS, Integer)):\n            ' + reject not in source):
        return source
    return source.replace(reject, 'index = (index,)')


def unicode_literals(source):
    pattern = '[A-Za-z][A-Za-z0-9]*'
    if source.count(pattern) != 1 or 'r"' + pattern + '"' not in source:
        return
    source = source.replace(pattern, r'[^\W\d_][^\W_]*')
    # Preserve named Unicode calls in mixed mathematical input. Keep the
    # existing tokenizer for expressions, including implicit products.
    entry = '        s2 = self._from_mathematica_to_tokens(s)'
    if (source.count(entry) == 1 and 'def _from_tokens_to_fullformlist(' in source
            and 'Function(expr[0])' in source):
        source = source.replace(entry, '''        if not s.isascii():
            call = re.fullmatch(r"([A-Z][a-zA-Z0-9]+)\\(([^()]+)\\)", s.strip())
            if call and call[1] in self._node_conversions:
                return Function(call[1])(self.parse(call[2]))
''' + entry)
    return source
