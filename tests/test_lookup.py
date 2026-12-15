import unittest
from inference.lookup import Lookup
class LookupTests(unittest.TestCase):
    def test_suffix(self):
        s=Lookup([10,11,12,13,14])
        s.extend([10,11])
        draft,x=s.propose()
        self.assertEqual(draft,[12,13,14,10,11])
        self.assertEqual(x[:2],[2,5])
        self.assertEqual(x[5],1)
    def test_empty(self):
        self.assertEqual(Lookup([1,2,3]).propose(),([],None))
    def test_limits(self):
        s=Lookup([42]*100)
        self.assertLessEqual(len(s.propose()[0]),7)
        self.assertEqual(s.propose()[1][0],16)
    def test_chunking(self):
        s=Lookup([1,2,3,4])
        t=Lookup([1,2,3,4])
        more=[1,2,3,1,2,3,4,5,6,1]
        s.extend(more)
        for i in more: t.extend([i])
        self.assertEqual(s.propose(),t.propose())

class PolicyTests(unittest.TestCase):
    def test_leaves(self):
        from inference.policy import predict
        cases=[
          ([1,7,11,1,1,0,0,6],0.1154517391304345),
          ([3,7,11,3,3,0,0,6],0.8780897435897449),
          ([2,7,11,3,3,1,1,6],1.070181818181819),
          ([2,7,11,7,7,1,1,6],5.252000000000001),
          ([4,7,11,1,1,0,1,6],1.6650434782608698),
          ([14,7,21,1,1,0,1,6],4.35199999999998),
          ([15,7,11,1,1,0,3,6],3.7519999999999984),
          ([16,7,11,1,1,0,4,6],0.661090909090909)]
        for x,y in cases: self.assertEqual(predict(x),y)
        with self.assertRaises(ValueError): predict([float('nan')]*8)
