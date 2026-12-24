"""Build a portable retrieval index from synthetic examples only."""
import csv
import json
import sys
from pathlib import Path
from turn_teacher import examples
from turn_planner import LABELS, fields

def build(folder):
    groups = {name: [] for name in LABELS}
    train, test = examples('train'), examples('test')
    assert not {tuple(fields(h,t)[:3]) for h,t,_ in train} & {tuple(fields(h,t)[:3]) for h,t,_ in test}
    output = folder.parent/'experiments/policy_lab/turn-context'
    output.mkdir(parents=True, exist_ok=True)
    with (output/'turn-training.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['initial_goal','recent_goal','reply','current','intent'])
        for h,t,label in train:
            row = fields(h,t)
            writer.writerow(row+[label])
            if row not in groups[label]:
                groups[label].append(row)
    (folder/'turn-examples.json').write_text(json.dumps(list(groups.values()),ensure_ascii=False))
    print(len(train),len(test),[len(group) for group in groups.values()])

if __name__=='__main__':
    build(Path(sys.argv[1]).resolve())
