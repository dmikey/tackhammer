"""Measure model input length on the same three localized observations."""
from pathlib import Path
from transformers import AutoTokenizer
import json,sys
from feedback_batch import recovered,unseen

old,cur,runtime=map(Path,sys.argv[1:])
out=Path(__file__).parent
tok=AutoTokenizer.from_pretrained(str(runtime/'model-fast'),local_files_only=True)
unseen.DATA=cur/'data'
db=unseen.rows()
def size(q):
    return len(tok.apply_chat_template([dict(role='user',content='Next repair: '+q[:500])],
                                        add_generation_prompt=True,tokenize=True,return_dict=False,enable_thinking=False))
rows=[]
for i,r in enumerate(recovered(old,cur)):
    if i not in (0,2,17):continue
    meta=json.loads((out/f'routed{i}/batch.json').read_text())['rows'][0]['meta']
    previous=next(s[1:] for s in r['patch'].splitlines() if s.startswith('+') and not s.startswith('+++'))
    issue=db[r['id']]['problem_statement']
    full=f"Issue: {issue[:160]}\nAttempt: {previous[:80]}\nEvidence: {meta['reason']}"
    rows.append(dict(id=r['id'],full=size(full),compact=size(meta['context'])))
print(json.dumps(rows))
