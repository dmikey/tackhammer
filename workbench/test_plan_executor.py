from unittest import TestCase
from unittest.mock import Mock
from pathlib import Path
import json
import plan_executor as plan

class Plans(TestCase):
    def test_nested(self):
        self.assertEqual(plan.execute("sum(sorted([7,2,5])[:2])"),7)
        self.assertEqual(plan.execute("'-'.join('A B'.lower().split())"),'a-b')
        self.assertEqual(plan.execute('prev[1:] + prev[:1]',[6,1,8]),[1,8,6])
        self.assertEqual(plan.execute("prev.replace('a','x').upper()",'area'),'XREX')

    def test_invalid(self):
        for source in ('91','prev','9 ** 10000','[2]*300','open("a")',"prev.__class__",
                       "prev.format(4)",'1//0','[1][9]','(lambda: 3)()','len([1])*'+'8'*90):
            with self.subTest(source=source),self.assertRaises((ValueError,KeyError,IndexError,ArithmeticError,TypeError)):
                plan.execute(source,'test')

    def test_provenance(self):
        self.assertEqual(plan.checked('8*4+7','eight packages of 4 plus 7',None),'39')
        self.assertEqual(plan.checked('sum(prev)','Total?',('values','[5, 8]')),'13')
        for expr in ('7+50','sum(prev)',"'fabricated'.upper()"):
            with self.assertRaises(ValueError):plan.checked(expr,'seven rows',None)

    def test_context_boundary(self):
        old=dict(user='value?',assistant='47')
        self.assertIsNone(plan.context([old],'New topic.'))
        self.assertIsNone(plan.context([old,dict(old,outcome='needs-work')],'repeat'))
        self.assertEqual(plan.context([old,dict(user='ok',assistant='ok')],'repeat'),('value?','47'))

    def test_retry_and_release(self):
        path=Path(plan.__file__).with_name('plans-v3')/'manifest.json'
        if not path.is_file():self.skipTest('Optional adapter unavailable')
        bank=Mock()
        token=Mock()
        token.decode.side_effect=['100','6*5']
        generate=Mock(return_value=dict(ids=[1],tps=1,peak=2))
        result=plan.infer({},'6 boxes of 5, just the total',None,token,bank,json.loads(path.read_text())['base'],generate,None,Mock())
        self.assertEqual(result['answer'],'30')
        self.assertEqual(result['tokens'],2)
        bank.select.assert_called_with(None)
