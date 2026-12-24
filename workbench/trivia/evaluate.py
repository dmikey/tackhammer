"""Score one independently worded clue per held-out fact, with and without retrieval."""
import json
from pathlib import Path
import re
import sys
import unicodedata
from mlx_lm import generate,load
from mlx_lm.sample_utils import make_sampler
from build import read_cards, SYSTEM
from teacher_clues import clues
from retrieve import Index


def normalized(text):
    value=unicodedata.normalize('NFKD',text.strip().casefold())
    value=''.join(c for c in value if not unicodedata.combining(c))
    value=re.sub(r"^(?:who|what|where) (?:is|are|was|were)\s+",'',value)
    return re.sub(r'[^a-z0-9]+','',value)


def benchmark(checkpoint, adapter, source, teacher, output, focused=False):
    cards=read_cards(source)
    heldout=[]
    used=set()
    for card,clue in clues(teacher,cards,'test'):
        if card['question'] not in used:
            heldout.append((card,clue))
            used.add(card['question'])
    try:
        from vectors import encoder
        semantic=encoder()
    except (ImportError,ValueError,OSError):
        semantic=None
    index=Index(cards,semantic)
    print('semantic retrieval',semantic is not None,flush=True)
    rows=[]
    settings=[('base',None)]
    if adapter is not None:
        settings.append(('lora',str(adapter)))
    for model_kind, weights in settings:
        model,tok=load(checkpoint,adapter_path=weights)
        for card,clue in heldout:
            evidence=index.rank(clue,n=1 if focused else 3)
            for connected in (False,True):
                task='Category: '+card['category']+'\n'+clue
                if connected:
                    task+='\nDated excerpts:\n'+'\n'.join(c['date']+' · '+c['evidence'] for c in evidence)
                guidance=SYSTEM
                if focused and connected:
                    from build import FOCUSED
                    guidance=FOCUSED
                prompt=tok.apply_chat_template([dict(role='system',content=guidance),dict(role='user',content=task)],
                                               tokenize=False,add_generation_prompt=True,enable_thinking=False)
                answer=generate(model,tok,prompt=prompt,max_tokens=32,sampler=make_sampler(temp=0))
                answer=answer.split('</think>')[-1].strip()
                correct=normalized(answer)==normalized(card['answer'])
                rows.append(dict(model=model_kind,rag=connected,event=card['event'],clue=clue,
                                 expected=card['answer'],answer=answer,correct=correct,
                                 retrieved=any(c['question']==card['question'] for c in evidence) if connected else None))
                print(model_kind,connected,card['event'],correct,flush=True)
        del model,tok
    output.write_text(json.dumps(rows,indent=2,ensure_ascii=False))
    for kind,_ in settings:
        for rag in (False,True):
            group=[row for row in rows if row['model']==kind and row['rag']==rag]
            print(kind,'with retrieval' if rag else 'closed book',sum(r['correct'] for r in group),'/',len(group),flush=True)


if __name__=='__main__':
    adapter=None if sys.argv[2]=='-' else Path(sys.argv[2])
    benchmark(sys.argv[1],adapter,*map(Path,sys.argv[3:6]),focused='--focused' in sys.argv[6:])
