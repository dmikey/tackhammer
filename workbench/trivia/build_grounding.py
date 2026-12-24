"""Train only the answer tokens, with dated evidence and close distractors."""
import json
from pathlib import Path
import random
import sys
from build import read_cards
from teacher_clues import clues

SYSTEM=("The excerpt is retrieved from a dated, checked source. Use it even if the event is newer than your training. "
        "If it answers the clue, output just the requested name, title, date or place. "
        "If the excerpt is unrelated or supports a different year, return NEED SOURCE.")


def record(task, rows, answer):
    context='\n'.join(row['date']+' · '+row['evidence'] for row in rows)
    return dict(messages=[dict(role='system',content=SYSTEM),dict(role='user',content=task+'\nDated excerpts:\n'+context),
                          dict(role='assistant',content=answer)])


def build(source,teacher,root):
    cards=read_cards(source)
    root.mkdir(parents=True,exist_ok=True)
    rng=random.Random(16)
    for part in ('train','valid','test'):
        this=[card for card in cards if card['split']==part]
        rows=[]
        for i,card in enumerate(this):
            others=[x for x in this if x['category']==card['category'] and x['event']!=card['event']]
            other=rng.choice(others) if others else None
            rows.append(record(card['question'],[card],card['answer']))
            if other:
                context=[card,other]
                rng.shuffle(context)
                rows.append(record(card['question'],context,card['answer']))
                if i%4==0:
                    rows.append(record(card['question'],[other],'NEED SOURCE'))
        if part=='train':
            for card,clue in clues(teacher,cards,'train'):
                rows.append(record(clue,[card],card['answer']))
        rng.shuffle(rows)
        (root/(part+'.jsonl')).write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows))
        print(part,len(rows))


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
