import unittest
from collections import Counter
from harness import match_parameter_ids
from type_teacher import examples


class RenderingIDs(unittest.TestCase):
    def test_unambiguous_parameter_result_preserved(self):
        name='test_file.py::test_format[value'
        for result in ('skipped','failed','passed'):
            raw={name+' with spaces]':result}
            self.assertEqual(match_parameter_ids(raw,{name})[name],result)
            self.assertNotIn(name,raw)

    def test_overlaps_are_not_credited(self):
        name='test.py::test_one[x'
        a,b=name+' a]',name+' b]'
        self.assertNotIn(name,match_parameter_ids({a:'passed',b:'passed'},{name}))
        self.assertNotIn(name,match_parameter_ids({a:'passed'},{name,a}))
        self.assertNotIn(name,match_parameter_ids({name+'yz]':'passed'},{name}))
        self.assertEqual(match_parameter_ids({name:'failed',a:'passed'},{name})[name],'failed')


class TeacherChecks(unittest.TestCase):
    def test_distinct_balanced(self):
        unique=set()
        for split,n in [('train',60),('dev',10),('test',30)]:
            rows=examples(split)
            self.assertEqual(len(rows),n)
            self.assertEqual(set(Counter(label for label,q in rows).values()),{n//5})
            for label,q in rows:
                self.assertNotIn(q[:500],unique)
                unique.add(q[:500])
