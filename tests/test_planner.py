import json,unittest
from inference.planner import Plan,ROOT,NAMES,expected,tables
from inference.lookup import Lookup

class TestPlanner(unittest.TestCase):
    def test_table_and_schema(self):
        schema=json.loads((ROOT/'length-schema.json').read_text())
        self.assertEqual(schema['features'],NAMES)
        for small in (False,True):
            self.assertEqual(len(tables(small)),12)
            for costs in tables(small).values():
                self.assertEqual(set(costs),{0,1,3,7})
                self.assertTrue(all(v>0 for v in costs.values()))

    def test_all_modes_with_short_remainders(self):
        for mode in ('joint','compact','boost','lean','stream','packed','fixed-1-16-7'):
            for small in (False,True):
                p=Plan(small,[5]*30,mode)
                self.assertIn(p.fp,[0,1])
                self.assertIn(p.bits,[8,16])
                if mode in ('compact','lean','stream','packed'): self.assertEqual(p.bits,8)
                self.assertEqual(p.choose(None,0,60),0)
                for remaining in range(1,8):
                    k=p.choose([6,7,8,2,1,1,4,5],remaining,200)
                    self.assertTrue(0<=k<=remaining)
                    if mode=='boost': self.assertEqual(k,remaining)

    def test_prompt_index_including_unsampled_tail(self):
        for length in (1,48,49,191,4096):
            ids=[i%13 for i in range(length)]
            plan=Plan(True,ids,'stream')
            lookup=Lookup(ids)
            for token in (1,2,3,8,0):
                lookup.extend([token])
                plan.prompt_index.extend([token])
                self.assertEqual(lookup.propose(),plan.prompt_index.propose())

    def test_replay(self):
        for small,name in enumerate(('traces.json','fast-traces.json')):
            sizes=set()
            for ids,output in json.loads((ROOT.parent/"tests"/name).read_text()):
                plan=Plan(small,ids,'joint')
                lookup=Lookup(ids)
                for t in output:
                    lookup.extend([t])
                    draft,x=lookup.propose()
                    k=plan.choose(x,len(draft),len(lookup.history))
                    self.assertLessEqual(k,len(draft))
                    sizes.add(k)
            self.assertEqual(sizes,{0,1,3,7})

    def test_dominance_requires_every_width_and_same_cache_bits(self):
        from unittest.mock import patch
        ids = [1,2,1,2]*50
        def costs(self, fp, bits, length):
            return {k:float(fp+1) for k in (0,1,3,7)}
        with patch.object(Plan, 'costs', costs), patch.object(Lookup,'propose',side_effect=AssertionError):
            self.assertEqual(Plan(False, ids, 'stream').fp,0)
        with patch.object(Plan, 'costs', costs), patch.object(Lookup,'propose',return_value=([],None)) as sample:
            Plan(False,ids,'joint')
            self.assertTrue(sample.called)
        with patch.object(Plan,'costs',return_value=costs(None,0,8,40)), patch.object(Lookup,'propose',return_value=([],None)) as sample:
            self.assertEqual(Plan(False,ids,'stream').fp,0)
            self.assertTrue(sample.called)

class SpecializedTreeTests(unittest.TestCase):
    def test_matches_original_schema(self):
        import random
        rng = random.Random(81)
        root = json.loads((ROOT/'length-schema.json').read_text())['policy']['tree']
        for small in (False, True):
            for width in (1,3,7):
                for _ in range(400):
                    features = [rng.randrange(32) for _ in range(8)]
                    row = dict(zip(NAMES,[int(small),*features,width]))
                    node = root
                    while 'feature' in node:
                        node = node['le' if row[node['feature']]<=node['threshold'] else 'gt']
                    self.assertEqual(expected(small,features,width),min(width,max(0,node['value'])))
