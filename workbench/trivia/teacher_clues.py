"""Apply teacher wording while keeping source answers and event splits fixed."""
import json
from pathlib import Path
import re
import sys
from build import read_cards, SYSTEM


def clues(file, cards, split):
    receipt=json.loads(file.read_text())
    content=''.join(item.get('text','') for item in receipt['output']['message']['content'])
    parsed=json.loads(content)
    for key, proposals in parsed.items():
        card=cards[int(key)]
        if card['split']!=split:
            raise ValueError('Teacher output crossed the event split')
        for clue in proposals:
            if not isinstance(clue,str) or not 15<=len(clue)<=250 or '\n' in clue:
                continue
            term=re.escape(card['answer'].casefold())
            if re.search(r'(?<!\w)'+term+r'(?!\w)',clue.casefold()):
                continue
            yield card,clue


def augment(cards_file, teacher, data_dir):
    cards=read_cards(cards_file)
    with (data_dir/'train.jsonl').open('a') as f:
        for card,clue in clues(teacher,cards,'train'):
            question='Category: '+card['category']+'\n'+clue
            messages=[dict(role='system',content=SYSTEM),dict(role='user',content=question),
                      dict(role='assistant',content=card['answer'])]
            f.write(json.dumps(dict(messages=messages),ensure_ascii=False)+'\n')

if __name__=='__main__':
    augment(*map(Path,sys.argv[1:]))
