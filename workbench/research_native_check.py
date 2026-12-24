"""Audit a fresh native QA transcript. Transport and literal attribution only, not factual correctness."""
from pathlib import Path
import json
import re
import sys

def audit(folder):
    log=(folder/'native.log').read_text()
    cases=json.loads((folder/'scenarios.json').read_text())
    if 'policy Auto' not in log or 'Unexpected' in log or not log.strip().endswith('DONE'):
        raise ValueError('Incomplete run or interaction required')
    turns=re.split(r'(?m)^Chat ',log)[1:]
    expected=[(i,j,q) for i,chat in enumerate(cases) for j,q in enumerate(chat)]
    if len(turns)!=len(expected):raise ValueError('Turn count mismatch')
    for turn,(i,j,q) in zip(turns,expected):
        if turn.splitlines()[0]!=q:raise ValueError('Different scenario')
        if 'Background true sidebar false needsInput false' not in turn or 'newTurn true' not in turn:
            raise ValueError('Check background state at '+q)
        match=re.search(r'(?ms)^Reply Browser · MCP - (.*?)\nBackground ',turn)
        if not match:raise ValueError('Missing browser answer at '+q)
        answer=match[1].strip()
        quoted=None
        if re.search(r'(?i)\b(?:quote|verbatim)\b',q):
            snap=folder/f'snap-{i}-{j}.json'
            if snap.stat().st_mtime<(folder/'scenarios.json').stat().st_mtime:
                raise ValueError('Stale snapshot')
            evidence=json.loads(snap.read_text())['passages']
            quoted=any(answer in item['body'] for item in evidence) and bool(answer)
        yield dict(question=q,answer=answer,clicks=turn.count('Native start browser_click'),
                   literal_match=quoted,unverified='couldn’t' in answer.lower())

if __name__=='__main__':
    print(json.dumps(list(audit(Path(sys.argv[1]))),indent=2,ensure_ascii=False))
