"""Independent deterministic replay of the exported CPU tree against training CSV."""
from pathlib import Path
import csv,hashlib,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'workbench'))
from mcp_intent import discovery_probability
from expanded import rows
from holdout import CASES
from validation import CASES as dev

def normalize(text):
    return ' '.join(text.lower().strip(' .?!').split())

def audit():
    dataset=Path(__file__).with_name('v3.csv')
    print('Source',hashlib.sha256(dataset.read_bytes()).hexdigest())
    training=set(map(normalize,rows))
    for name,group in [('development',dev),('regression',CASES)]:
        test={normalize(x) for v in group.values() for x in v}
        print(name,len(test),'exact overlaps',len(test & training))
        assert not test & training
    positives=correct=count=0
    with dataset.open() as f:
        for sample in csv.DictReader(f):
            label=int(sample.pop('discovery'))
            score=discovery_probability({k:float(v) for k,v in sample.items()})
            assert score is not None and 0<=score<=1
            positives+=label
            count+=1
            correct+=int((score>=.5)==label)
    print(count,'rows',positives,'positive',correct,'correct (includes training data)')
if __name__=='__main__':audit()
