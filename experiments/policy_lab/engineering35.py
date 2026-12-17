"""Train on compact edits and abstentions. Split identifiers and request wording by family."""
import json,random,sys
from pathlib import Path
import dialogue,debug_curriculum
from polyglot_line import prompt

def rows():
    for q,a in debug_curriculum.repairs():
        yield q,a
        yield q.rsplit('\n',1)[0]+'\n'+a,'SKIP'
        yield q.split(' repair:')[0]+' repair: Explain this calculation.\n'+q.split('\n',1)[1],'SKIP'

def prepare(dst,rt):
    dialogue.prepare(dst,rt/'model-q35/0.8B')
    examples=list(dict.fromkeys(rows()))
    random.Random(1903).shuffle(examples)
    for filename,pairs in [('train',examples),('valid',list(debug_curriculum.repairs(True))[::17])]:
        with (dst/(filename+'.jsonl')).open('w') as f:
            for q,a in pairs:
                print(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])),file=f)
    cfg=json.loads((dst/'run.yaml').read_text())
    cfg.update(batch_size=2,iters=120,steps_per_eval=120,save_every=120,max_seq_length=112,learning_rate=.00009)
    (dst/'run.yaml').write_text(json.dumps(cfg))
if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))
