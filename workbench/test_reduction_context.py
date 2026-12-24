import unittest
from studio_agent import reduction_context
class ContextTests(unittest.TestCase):
    def test_unfamiliar_fields(self):
        for field in ['department','bin_id','species']:
            s=f'def collect(samples):\n counts={{}}\n for tag,{field},qty in samples:\n  counts[{field}]=counts.get({field},0)+qty\n return counts'
            guide=reduction_context(s)
            self.assertIn(f'counts[{field}]',guide)
            self.assertIn('tag, '+field+', qty',guide)
            self.assertEqual(reduction_context(s.replace('return counts','return None')),'')
            self.assertEqual(reduction_context(s+'\n for _ in samples: pass'),'')
    def test_other_functions(self):
        for s in ('def broken(', 'def greet(name): return name', 'for msg in stream: print(msg)'):
            self.assertEqual(reduction_context(s),'')
