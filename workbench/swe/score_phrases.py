"""Compare adapters and gated decisions on independent synthetic descriptions."""
import json
from pathlib import Path
import re
import sys
from repair_selector import Selector, calibrate, evaluate_groups, expression_inputs, mix, read


def examples(file, labels):
    parts=json.loads(file.read_text())['output']['message']['content']
    raw=''.join(p.get('text','') for p in parts).strip()
    rows=json.loads(raw.removeprefix('```json').removesuffix('```').strip())
    if sorted(r[0] for r in rows)!=list(range(len(labels))):
        raise ValueError('Missing or repeated class')
    for index,*phrases in rows:
        answer=labels[index]
        names=sorted(expression_inputs(answer))
        for phrase in phrases:
            if not isinstance(phrase,str) or not 8<len(phrase)<240 or '\n' in phrase:
                continue
            if not set(names)<=set(re.findall(r'\w+',phrase)):
                continue
            q='Return one Python expression using '+', '.join(names)+'. Goal: '+phrase
            yield dict(messages=[dict(content=q),dict(content=answer)])


def key(row):
    return tuple(re.findall(r'\w+',row['messages'][0]['content'].casefold()))


if __name__=='__main__':
    src,extra,folder=map(Path,sys.argv[1:])
    base=mix(read(src/'intent/data/train.jsonl')+read(extra/'intent/data/train.jsonl'))
    labels=sorted({r['messages'][1]['content'] for r in base})
    merged=mix(base+list(examples(folder/'train.json',labels)))
    seen={key(r) for r in merged}
    fresh=[r for r in mix(examples(folder/'holdout.json',labels)) if key(r) not in seen]
    for rows in [base,merged]:
        model=Selector.fit(rows)
        threshold=calibrate(rows)
        scores=[]
        for r in fresh:
            q,gold=[m['content'] for m in r['messages']]
            label,score,gap=model.predict(q)
            scores.append((label==gold,min(score,gap)>=threshold))
        print(len(rows),'trained, held-out exact',sum(ok for ok,_ in scores),len(scores),
              'accepted correct/total',sum(ok and take for ok,take in scores),sum(take for _,take in scores))
        if (extra/'intent/evaluated.jsonl').is_file():
            evaluate_groups(src,extra/'intent',model,threshold)
