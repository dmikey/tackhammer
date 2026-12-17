"""Locate redundant transitions by matching old/new attribute paths in side effects."""
import ast
import re


def field(expr):
    attrs = []
    while isinstance(expr, ast.Attribute):
        attrs.append(expr.attr)
        expr = expr.value
    if isinstance(expr, ast.Name) and attrs:
        return expr.id, tuple(reversed(attrs))


def transitions(source, issue):
    if not re.search(r'\b(?:no[- ]?op|do nothing|skip unchanged)\b', issue, re.I):
        return
    tokens = set(re.findall(r'\w+', issue))
    lines = source.splitlines(True)
    for owner in ast.parse(source).body:
        if not isinstance(owner, ast.ClassDef) or owner.name not in tokens:
            continue
        for method in owner.body:
            if not isinstance(method, ast.FunctionDef) or method.name.startswith('__'):
                continue
            # Returning inside a loop would skip unrelated remaining items.
            nested = {child for node in ast.walk(method)
                      if isinstance(node, (ast.For, ast.While, ast.AsyncFor, ast.ClassDef, ast.AsyncFunctionDef))
                      or (node is not method and isinstance(node, ast.FunctionDef))
                      for child in ast.walk(node)}
            for statement in ast.walk(method):
                if statement in nested:
                    continue
                if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
                    continue
                call = statement.value
                if not isinstance(call.func, ast.Attribute) or len(call.args) < 2:
                    continue
                left, right = call.args[-2:]
                a, b = field(left), field(right)
                if not a or not b or a[1] != b[1] or a[1][-1] not in tokens:
                    continue
                if not a[0].startswith('old_') or b[0] != 'new_' + a[0][4:]:
                    continue
                line = lines[statement.lineno-1]
                pad = line[:statement.col_offset]
                if pad.strip():
                    continue
                check = f'{ast.unparse(left)} == {ast.unparse(right)}'
                if any(isinstance(n, ast.If) and ast.unparse(n.test) == check for n in ast.walk(method)):
                    continue
                insertion = f'{pad}if {check}:\n{pad}    return\n'
                i = statement.lineno-1
                yield 'guard', f'Equal values still trigger {call.func.attr} when {check}.', ''.join(lines[:i]+[insertion]+lines[i:])


def omission(source, line, issue):
    """Find an existing empty-string convention for a named string hook."""
    if not re.search(r'\b(remove|omit|suppress)\b', issue, re.I):
        return
    classes = [n for n in ast.parse(source).body if isinstance(n, ast.ClassDef)]
    for owner in classes:
        for fn in owner.body:
            if not isinstance(fn, ast.FunctionDef) or fn.end_lineno != line or fn.name not in issue:
                continue
            if not re.search(r'\b'+re.escape(owner.name)+r'\b', issue):
                continue
            if len(fn.body)!=2 or not isinstance(fn.body[0],ast.If) or not isinstance(fn.body[1],ast.Return):
                continue
            cond, ret = fn.body
            if not isinstance(ret.value,ast.Name) or not isinstance(cond.test,ast.Name) or cond.test.id != ret.value.id:
                continue
            if cond.orelse or len(cond.body)!=1:
                continue
            op=cond.body[0]
            if not (isinstance(op,ast.AugAssign) and isinstance(op.target,ast.Name)
                    and op.target.id==ret.value.id and isinstance(op.op,ast.Add)
                    and isinstance(op.value,ast.Constant) and isinstance(op.value.value,str)):
                continue
            for peer in classes:
                if peer is owner:
                    continue
                for method in peer.body:
                    if not isinstance(method,ast.FunctionDef) or method.name!=fn.name:
                        continue
                    if any(isinstance(n,ast.Return) and isinstance(n.value,ast.Constant)
                           and n.value.value=='' for n in ast.walk(method)):
                        lines=source.splitlines(True)
                        lines[cond.lineno-1:line]=[' '*cond.col_offset+"return ''\n"]
                        return ''.join(lines)
