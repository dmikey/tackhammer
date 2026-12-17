import json,random,sys
from pathlib import Path
import dialogue,voice_care,voice_v2
def prepare(rt,dst):
    dialogue.prepare(dst,rt/'model-fast')
    rows=voice_v2.ROWS+voice_care.ROWS+dialogue.TRAIN+[
    ("Good morning, how's it going?","Good morning! Ready to help. What's on your mind?"),
    ("Hi, how have you been?","Hi! Ready to get started. How are you doing?"),
    ("Hey!","Hey! What's up?"),
    ("How is your day going?","I'm ready for whatever you've got. How's your day going?"),
    ("Hi there.","Hi! What are we working on today?"),
    ("Hi friend","Hey, good to see you. How's it going?")]
    for a,b in [('Paris','Madrid'),('Seattle','Denver'),('Tokyo','Kyoto'),('Bristol','London'),('Dublin','Cork'),('Boston','Austin'),('Berlin','Hamburg'),('Seattle','Portland'),('Lima','Quito'),('Houston','Chicago')]:
        rows.extend([(f'We picked {a}.','Got it.',f'Change that to {b}.','Updated.','Where are we going?',b+'.'),
                     (f'The event was in {a}.','Okay.',f'It has moved to {b}.','Got it.','Where is it being held?',f'In {b}.')])
    random.Random(42).shuffle(rows)
    (dst/'train.jsonl').write_text(''.join(json.dumps(dict(messages=dialogue.messages(r)))+'\n' for r in rows))
    cfg=json.loads((dst/'run.yaml').read_text())
    cfg.update(iters=84,batch_size=2,save_every=84,steps_per_eval=84,learning_rate=.000065)
    (dst/'run.yaml').write_text(json.dumps(cfg))
if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))
