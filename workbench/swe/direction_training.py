"""Synthetic counterfactual operation pairs. Independent of repository patches."""
import json
from pathlib import Path
import random
import re
import sys
from intent_expression import prepare,rename


def build(source, target):
    rng=random.Random(457)
    blocked=set()
    for name in ('../verified/test.jsonl','boundaries/transfer.jsonl','judgment/transfer.jsonl','contrast/transfer.jsonl'):
        for row in map(json.loads,(source/name).read_text().splitlines()):
            blocked.add(prepare(row['messages'][0]['content'])[0])
    examples={}
    seen=set()
    def add(prompt,answer):
        if prompt not in blocked:
            examples.setdefault(prompt,set()).add(answer)
    old=list(map(json.loads,(source/'intent/data/train.jsonl').read_text().splitlines()))
    for row in old:
        seen.add(row["messages"][0]["content"])
        q,a=[m['content'] for m in row['messages']]
        if 'using left, right.' in q:
            # Reverse the operand roles in the description and expression together.
            header,desc=q.split('Goal: ')
            flip={'left':'right','right':'left'}
            if all(re.search(r'\b'+word+r'\b',desc) for word in flip):
                add(header+'Goal: '+re.sub(r'\b(left|right)\b',lambda m:flip[m[0]],desc),rename(a,flip))
    tasks=[
      ('left - right','Which {items} are unique to left when compared against right?'),
      ('left - right','Keep the {items} from left, excluding every one seen in right.'),
      ('left - right','Subtract the {items} in right from those in left.'),
      ('left + right','Append the {items} in right to the {items} in left.'),
      ('left + right','The {items} on left precede the ones on right in the merged sequence.'),
      ('left / right','Compute a per-unit rate from the total on left and units on right.'),
      ('left / right','Use the {items} count on right as divisor for left.'),
      ('left.startswith(right)','Check that the {items} identifier left begins with the prefix right.'),
      ('left.startswith(right)','Test whether right occurs at offset zero of left.'),
      ('input[:1]','Give back a slice containing just the first of the {items}.'),
      ('input[-1:]','Keep at most one of the {items}, from the end, in its original container.'),
      ('input[-1]','Pick the last of the {items} directly. Do not wrap it.'),
      ('input[0]','Return the first of the {items} as a scalar.'),
      ('input[::2]','Select the {items} at offsets 0, 2, 4 and so on.'),
      ('input[1::2]','Select the {items} at offsets 1, 3, 5 and so on.'),
      ('input[1:]','Drop the first of the {items} and return the remainder.'),
      ('input[:-1]','Discard only the final entry of the {items}.'),
      ('input[2:]','Start at offset two and keep the rest of the {items}.'),
      ('input[:-2]','Keep all of the {items} except the last pair.'),
      ('list(input)','Materialize the {items} in arrival order without modifying duplicates.'),
      ('len(input)','How many {items} are in the sequence, including repeated entries?'),
      ('input[::-1]','Reverse the {items} by position regardless of value.'),
      ('sorted(input)','Arrange the {items} from low to high, preserving duplicates.'),
      ('any(input)','Do any of the {items} evaluate as true?'),
      ('all(input)','Are all of the {items} truthy, even for an empty collection?')]
    for answer,task in tasks:
        binary='left' in answer
        for label in 'samples events records alerts orders jobs receipts files readings values rows comments packets routes tokens names entries keys tasks messages counters projects users payments sessions deliveries colors items variables scores prices offsets'.split():
            desc=task.format(items=label)
            for reverse in range(1+int(binary)):
                mapping={'left':'right','right':'left'} if reverse else {'left':'left','right':'right'}
                goal=re.sub(r'\b(left|right)\b',lambda m:mapping[m[0]],desc)
                add('Return one Python expression using '+('left, right' if binary else 'input')+'. Goal: '+goal,
                    rename(answer,mapping) if binary else answer)
    extra=[dict(messages=[dict(role='user',content=q),dict(role='assistant',content=next(iter(answers)))])
           for q,answers in examples.items() if len(answers)==1 and q not in seen]
    rng.shuffle(extra)
    rows=rng.sample(old,384)+extra[:640]
    assert len(rows)==1024
    rng.shuffle(rows)
    target.mkdir(parents=True,exist_ok=True)
    for name,group in [('train',rows),('valid',extra[640:704])]:
        assert group and all(r['messages'][0]['content'] not in blocked for r in group)
        (target/(name+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in group))
    print('examples',len(rows),'unique prompts',len({r['messages'][0]['content'] for r in rows}),flush=True)


if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]))
