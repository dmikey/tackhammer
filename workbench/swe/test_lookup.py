"""Check the bounded Impulse history against exhaustive suffix matching."""
import collections
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from inference.lookup import Lookup


class LookupTests(unittest.TestCase):
    def test_equivalent_suffixes(self):
        rng = random.Random(82)
        for ids in ([1]*4096, [rng.randrange(4000) for _ in range(8192)],
                    [rng.randrange(10) for _ in range(256)]*32):
            model = Lookup(ids[:1])
            positions = collections.defaultdict(list)
            recent = collections.deque(maxlen=8)
            for i,token in enumerate(ids):
                if i:
                    ends = positions[ids[i-1]]
                    if ends:
                        recent.append(int(ids[ends[-1]] == token))
                    ends.append(i)
                    model.extend([token])
                matches = positions[token][-32:]
                if not matches:
                    self.assertEqual(model.propose(), ([],None))
                    continue
                def length(end):
                    for size in range(min(16,end),0,-1):
                        if ids[end-size:end] == ids[i+1-size:i+1]:
                            return size
                source = max(reversed(matches),key=length)
                draft = ids[source:min(source+7,i+1)]
                features = [length(source),len(draft),i+1-source,len(matches),
                            sum(ids[p]==draft[0] for p in matches),0,sum(recent),len(set(draft))]
                self.assertEqual(model.propose(),(draft,features))
            self.assertTrue(all(isinstance(v,int) or len(v)<=64 for v in model.index.values()))
