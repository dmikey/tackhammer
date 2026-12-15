"""Route task shapes covered by the exact-edit study."""
import re
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent.parent/'exact-edit'

def route(source,instruction):
    single=re.fullmatch(r'Replace every literal occurrence of "([^"]+)" with "[^"]+"\.',instruction)
    missing=re.fullmatch(r'Replace "([^"]+)" with "[^"]+" wherever it occurs\. If it is absent, copy the input exactly\.',instruction)
    scoped=re.fullmatch(r'On line \d+ only, replace "[^"]+" at the end of the count field with "[^"]+"\.',instruction)
    double=re.fullmatch(r'Replace every literal "([^"]+)" with "[^"]+", and every literal "[^"]+" with "[^"]+"\. Apply both substitutions to the original text\.',instruction)
    lines=source.splitlines()
    if not (single or missing or scoped or double) or not 1<=len(lines)<=4:
        return '4B local'
    if any(not re.search(r'(?i)\b(region|territory|units|count)\b',line) for line in lines):
        return '4B local'
    if not (ROOT/'route-schema.json').is_file():
        return '4B local'
    sys.path.insert(0,str(ROOT))
    from router_io import fallback
    features=dict(lines=len(lines),source_chars=len(source.rstrip('\n')),operations=2 if double else 1,
                  scoped=int(scoped is not None),missing=int(missing is not None),
                  target_hits=source.count((single or double)[1]) if single or double else int(scoped is not None))
    return '4B local' if fallback(features) else '0.6B adapter'


def constant_edit(source, instruction):
    """Resolve explicit integer settings before allocating model weights."""
    import ast
    match=re.fullmatch(r'(?:Set|Change|Update) ([A-Z][A-Z_0-9]*) to (0|[1-9][0-9]{0,17})(?: and keep ([A-Z][A-Z_0-9]*) unchanged)?[.]?',instruction)
    if not match or match[1]==match[3]:
        return
    try:
        tree=ast.parse(source)
    except (SyntaxError,ValueError):
        return
    settings={}
    for node in tree.body:
        if not (isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name)
                and isinstance(node.value,ast.Constant) and type(node.value.value) is int):
            return
        key=node.targets[0].id
        if key in settings:
            return
        settings[key]=node.value
    if match[1] not in settings or (match[3] and match[3] not in settings):
        return
    value=settings[match[1]]
    if value.value==int(match[2]):
        raise ValueError('The setting already has that value.')
    lines=source.encode().splitlines(keepends=True)
    line=lines[value.lineno-1]
    lines[value.lineno-1]=line[:value.col_offset]+match[2].encode()+line[value.end_col_offset:]
    return b''.join(lines).decode()
