"""Compare generated corrections and abstentions on the same held-out prompts."""
import ast
import json
from pathlib import Path
import sys

def score(reply, target):
    if target == 'SKIP':
        return reply.strip() == 'SKIP'
    def parse(text):
        number, code = text.strip().split('|',1)
        return int(number), ast.dump(ast.parse(code.strip()))
    try:
        return parse(reply)==parse(target)
    except (ValueError, SyntaxError, RecursionError):
        return False

def evaluate(base, data, use_adapter):
    from mlx_lm import load
    from run import generate
    from specialist_output import decoded
    model,tok=load(str(base),adapter_path=str(data/'adapter') if use_adapter else None)
    for row in (data/'test.jsonl').read_text().splitlines():
        question,target=[r['content'] for r in json.loads(row)['messages']]
        output=generate(model,tok,question,'stream',36)
        reply=decoded(tok.decode(output['ids']))
        print(json.dumps(dict(question=question,reply=reply,target=target,
                              correct=len(output['ids'])<36 and score(reply,target))),flush=True)

if __name__=='__main__':
    evaluate(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]=='adapter')
