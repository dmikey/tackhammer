"""Evaluate greedy action output against unseen topics and decision templates."""
from pathlib import Path
import json,sys,re
from collections import Counter
from mlx_lm import load,generate

def evaluate(root,model_path,candidate=None):
    model,tok=load(model_path,adapter_path=candidate)
    rows=[json.loads(row)['messages'] for row in (root/'test.jsonl').read_text().splitlines()]
    target=root/('candidate-results.jsonl' if candidate else 'base-results.jsonl')
    correct=Counter()
    with target.open('w') as log:
        for messages in rows:
            prompt=tok.apply_chat_template(messages[:-1],add_generation_prompt=True,tokenize=False,enable_thinking=False)
            answer=generate(model,tok,prompt=prompt,max_tokens=8,verbose=False).strip()
            expected=messages[-1]['content']
            if answer==expected:correct[expected]+=1
            print(json.dumps(dict(input=messages[-2]['content'],expected=expected,predicted=answer)),file=log,flush=True)
    print(target,sum(correct.values()),len(rows),dict(correct))

if __name__=='__main__':evaluate(Path(sys.argv[1]),*sys.argv[2:])
