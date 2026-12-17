"""Inspect advice sensitivity to compact evidence without modifying sealed predictions."""
import sys
from pathlib import Path
import json
import engine
from feedback_repair import classify

engine.HOME=Path(sys.argv[1])
root=Path(__file__).resolve().parent
for name,adapter in [('prior',root.parent/'repair-types/dispatch'),('first',root/'adapter'),('second',root/'contrast')]:
    for directory in sorted(root.glob('second*/batch.json')):
        row=json.loads(directory.read_text())['rows'][0]
        reason=row['meta']['reason'].split(' Local rank score')[0]
        print(json.dumps(dict(case=row['id'],adapter=name,edit=row['meta']['chosen'],
              evidence_only=classify('Evidence: '+reason,adapter),
              full=row['meta']['advice'])),flush=True)
