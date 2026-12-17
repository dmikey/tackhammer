"""Python call contracts supported by source and explicit report evidence."""
import ast
import re

def metadata_repairs(source,issue):
    """Propagate metadata lost by a standard partial applied to a bound callable."""
    if not re.search(r'\b(?:metadata|wrapper|attributes?)\b|__\w+__',issue,re.I):return
    tree=ast.parse(source)
    names={alias.name:alias.asname or alias.name for node in tree.body
           if isinstance(node,ast.ImportFrom) and node.module=='functools' for alias in node.names}
    if 'partial' not in names or 'update_wrapper' not in names:return
    for stmt in ast.walk(tree):
        if not isinstance(stmt,ast.Assign) or stmt.lineno!=stmt.end_lineno:continue
        val=stmt.value
        if not isinstance(val,ast.Call) or not isinstance(val.func,ast.Name) or val.func.id!=names['partial'] or not val.args:continue
        bound=val.args[0]
        if not isinstance(bound,ast.Call) or not isinstance(bound.func,ast.Attribute) or bound.func.attr!='__get__':continue
        original=bound.func.value
        if not isinstance(original,ast.Name) or not re.search(r'\bpartial\b',issue):continue
        lines=source.splitlines(True)
        old=ast.get_source_segment(source,val)
        lines[stmt.lineno-1]=lines[stmt.lineno-1].replace(old,f"{names['update_wrapper']}({old}, {original.id})",1)
        yield 'protocol',f'The bound callable is a partial. Decorators consume its metadata, but partial does not inherit the original function attributes.', ''.join(lines)

def ignored_transform(source,line,issue):
    """An issue-quoted pure transform discarded on a proven writable output parameter."""
    if not re.search(r'returns? (?:a )?(?:new|copy)|not (?:an? )?in.place',issue,re.I):return
    tree=ast.parse(source)
    for fn in ast.walk(tree):
        if not isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)) or not fn.lineno<line<=fn.end_lineno:continue
        for stmt in ast.walk(fn):
            if not isinstance(stmt,ast.Expr) or stmt.lineno!=line or stmt.end_lineno!=line:continue
            call=stmt.value
            if not isinstance(call,ast.Call) or not isinstance(call.func,ast.Attribute):continue
            receiver=call.func.value
            if not isinstance(receiver,ast.Name) or receiver.id not in {a.arg for a in fn.args.args}:continue
            if not any(isinstance(n,ast.Subscript) and isinstance(n.ctx,ast.Store)
                       and isinstance(n.value,ast.Name) and n.value.id==receiver.id for n in ast.walk(fn)):continue
            expression=ast.get_source_segment(source,call)
            if expression not in issue:continue
            return f'{receiver.id}[:] = {expression}'
