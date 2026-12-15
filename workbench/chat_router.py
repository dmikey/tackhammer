"""Feature extraction shared by the local router and M1 benchmark."""
from pathlib import Path
import json
import re

FEATURES=('words','symbols','has_code','has_workspace','context_files','reasoning','change_terms')
POLICY=Path(__file__).resolve().with_name('chat-route.json')

def features(prompt,has_workspace,hits):
    return dict(words=len(prompt.split()),symbols=len(re.findall(r'\b[A-Za-z]+(?:_[A-Za-z_]+|[A-Z][A-Za-z]+)\b',prompt)),
                has_code=int(any(marker in prompt for marker in ('```','def ','func ','=>','return ','=='))),
                has_workspace=int(has_workspace),context_files=len({h['path'] for h in hits}),
                reasoning=int(bool(re.search(r'\b(why|infer|trace|reason|will|output|edge case|calculate|result|compare)\b',prompt,re.I))),
                change_terms=int(bool(re.search(r'\b(fix|change|refactor|patch|review|bug)\b',prompt,re.I))))

def use_large(row):
    if not POLICY.exists():
        return bool(row['reasoning'] or row['has_code'] or row['change_terms'] or row['words']>=24)
    spec=json.loads(POLICY.read_text())['policy']
    node=spec['tree']
    while 'feature' in node:
        node=node['le' if row[node['feature']]<=node['threshold'] else 'gt']
    cutoff=spec['fallback_threshold']
    return node['value']>=cutoff if spec.get('comparison')=='>=' else node['value']>cutoff
