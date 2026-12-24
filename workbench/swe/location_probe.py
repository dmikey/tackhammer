"""Offline synthetic source ranking test. Parse fixture text without executing it."""
import ast
import json
from pathlib import Path
import sys
import tempfile
import agent_replay


def score(path):
    parts=json.loads(path.read_text())['output']['message']['content']
    raw=''.join(part.get('text','') for part in parts)
    rows=json.loads(raw.strip().removeprefix('```json').removesuffix('```'))
    right=0
    for row in rows:
        tree=ast.parse(row['source'])
        targets=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==row['target']]
        if len(targets)!=1:
            raise ValueError('Ambiguous fixture')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'module.py').write_text(row['source'])
            loc=agent_replay.source_location(root,row['issue'],{})
        right+=bool(loc and targets[0].lineno<=loc[1]<=targets[0].end_lineno)
    print(path.stem,right,len(rows))

if __name__=='__main__':
    for path in sorted(Path(sys.argv[1]).glob('*.json')):
        score(path)
