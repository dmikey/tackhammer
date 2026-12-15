import unittest
from mutations import rewrite

class EditChecks(unittest.TestCase):
    def test_copy(self):
        src='def stream():\n    d = {}\n    yield 1, d\n    yield d\n'
        updated=rewrite(src,1,4,'copy')
        self.assertEqual(updated,src.replace('1, d','1, d.copy()').replace('yield d','yield d.copy()'))
    def test_scope(self):
        self.assertIsNone(rewrite('def f():\n    yield value\n',1,2,'copy'))
        self.assertIsNone(rewrite('def f():\n    return list(x)\n',1,1,'order'))
    def test_bounds(self):
        src='def f(a):\n    return [a[i,j] for i in range(a.rows) for j in range(i)]\n# a.cols\n'
        self.assertIn('range(min(i, a.cols))',rewrite(src,1,2,'bounds'))
    def test_order(self):
        self.assertEqual(rewrite('return list(records)\n',1,1,'order'),'return sorted(records)\n')
    def test_limit(self):
        self.assertIsNone(rewrite('return list(xs)\n'*10,1,10,'order'))
if __name__=='__main__':unittest.main()
