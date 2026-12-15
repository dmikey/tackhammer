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
