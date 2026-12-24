import unittest
from studio_agent import python_region
class Span(unittest.TestCase):
    source='π=2\n\n@memo\nasync def send(v):\n    """opening\n\ndetails"""\n\n    return v\n\ndef reset():\n    pass\n'
    def test_function(self):
        a,b,c=python_region(self.source,'Repair send while keeping types')
        self.assertEqual(a+b+c,self.source)
        self.assertTrue(b.startswith('@memo'))
        self.assertTrue(b.endswith('return v'))
        self.assertNotIn('reset',b)
    def test_ambiguity(self):
        for q in ['send and reset','sending','unknown']:
            self.assertIsNone(python_region(self.source,q))
        self.assertIn('reset',python_region(self.source,'send and reset',11)[1])
    def test_invalid(self):
        self.assertIsNone(python_region('def missing(','missing'))
        self.assertIsNone(python_region('def t():\n    return "'+'x'*3600+'"','t'))
    def test_projection(self):
        from studio_agent import python_repair_view
        section=python_region(self.source,'send')[1]
        name,short,doc,restore=python_repair_view(section,'repair send')
        self.assertEqual(name,'send')
        self.assertIn('details',doc)
        self.assertEqual(restore(short),section)
        self.assertIsNone(restore(short.replace('send','wrong')))
        self.assertIsNone(restore(short+'\ndef other(): pass'))
        self.assertIsNone(python_repair_view(section,'fix docstrings'))
        self.assertIsNone(python_repair_view(section,'describe send'))
    def test_fallback(self):
        from studio_agent import python_fallbacks,missing_python_fallback
        code="def fetch(x): return x.read() or 'pending'"
        self.assertFalse(python_fallbacks(code,'change the fallback'))
        values=python_fallbacks(code,'keep the default unchanged')
        self.assertTrue(missing_python_fallback("def fetch(x): return x.load()",values))
        self.assertFalse(missing_python_fallback("def fetch(x): return x.load() or 'pending'",values))
