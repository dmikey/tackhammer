"""Run a separately phrased question set through the same evidence selection as chat."""
import json,sys
from pathlib import Path
from collections import Counter
from trivia.reference import choose, cards

from mlx_lm import generate,load
from mlx_lm.sample_utils import make_sampler
from trivia.reference import messages, verify
def run():
    model,tok=load(sys.argv[1])
    rows=[]
    for i,q in sorted(json.load(open(sys.argv[2])).items(), key=lambda item:int(item[0])):
        if not q:continue
        expected=cards()[int(i)]
        match=choose(q)
        answer=''
        if match:
            prompt=tok.apply_chat_template(messages(q,match),tokenize=False,add_generation_prompt=True,enable_thinking=False)
            answer=generate(model,tok,prompt=prompt,max_tokens=40,sampler=make_sampler(temp=0)).split('</think>')[-1].strip()
        correct=bool(match and verify(answer,match)==expected)
        rows.append(dict(question=q,expected=expected['answer'],retrieved=match and match['answer'],answer=answer,correct=correct,category=expected['category']))
        print(i,correct,answer,flush=True)
        Path(sys.argv[3]).write_text(json.dumps(rows,ensure_ascii=False,indent=2))
    print(Counter((r['category'],r['correct']) for r in rows))
if __name__=='__main__':run()
