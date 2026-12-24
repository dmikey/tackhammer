"""Bounded deterministic evidence for coding tasks and read-only VM checks."""
import re
from pathlib import Path
from studio_tasks import redact

_FRAME=re.compile(r'''(?:^|[\s("'])((?:[\w.@+-]+/|/)*[\w@+-]+\.[a-zA-Z0-9]+)(?::|", line )([1-9]\d{0,7})(?=\D|$)''')
_FAILURE=re.compile(r'\b(?:\w*error\w*|failed|failure|panic|fatal|exception|expected|actual|caused by|assertion|timed out|timeout|traceback)\b',re.I)

def locations(files,log):
    """Accept only a unique match inside the supplied scope. Never open log paths."""
    found={}
    for raw,n in _FRAME.findall(log):
        path=raw.removeprefix('./')
        matches=[p for p in files if path==p or path.endswith('/'+p)]
        if not matches and '/' not in path:
            matches=[p for p in files if Path(p).name==path]
        if matches:
            longest=max(map(len,matches))
            if '/' in path:matches=[p for p in matches if len(p)==longest]
            if len(matches)==1 and int(n)<=files[matches[0]].count('\n')+1:
                found.setdefault(matches[0],int(n))
                if len(found)>=8:break
    return found

def excerpt(log,budget=850):
    # Keep distinct errors and stack frames, in order, with limited neighboring lines.
    log=re.sub(r'\x1b\[[0-9;]*[a-zA-Z]','',log[-128000:])
    lines=list(dict.fromkeys(redact(line)[:400] for line in log.splitlines() if line.strip()))
    if not lines:return ''
    frames=[i for i,line in enumerate(lines) if _FRAME.search(line)]
    errors=[i for i,line in enumerate(lines) if _FAILURE.search(line)]
    priority=errors[:1]+frames[:2]+errors[-2:]+frames[-2:]+[len(lines)-1,0]+errors+frames
    seen=set()
    for i in priority+[i+1 for i in priority[:10]]+list(range(len(lines))):
        if i in seen or i>=len(lines):continue
        size=len(lines[i])+1
        if size<=budget:
            seen.add(i)
            budget-=size
        if budget<4:break
    return '\n'.join(lines[i] for i in sorted(seen))
