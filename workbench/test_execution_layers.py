from unittest import TestCase
from unittest.mock import Mock,patch
import execution_layers as e

class Execution(TestCase):
    def test_context(self):
        old=dict(user='List only the output of an expression.', assistant='3')
        self.assertEqual(e.prior_turn([old],'Now repeat it.'),(old['user'],'3'))
        for row in (dict(old,outcome='needs-work'),dict(old,timer_setup=True),dict(old,assistant='')):
            self.assertIsNone(e.prior_turn([row],'Now repeat it.'))
        self.assertIsNone(e.prior_turn([old],'New topic. Repeat it.'))

    def test_grounding(self):
        self.assertEqual(e.verified_correction('3','6 × 2 = 12\n12','6 cars with 2 seats'),'12')
        for value in ['9 + 3\n12','6 × 2\n18','6 ** 2\n36','6 * 2\n12\nextra','3']:
            self.assertIsNone(e.verified_correction('3',value,'6 cars with 2 seats'))

    def test_cleanup(self):
        b=Mock()
        with patch.object(e,'manifest',return_value={'weights':{}}), patch.object(e,'select',return_value='python'), patch.object(e,'parts',return_value=[]):
            with self.assertRaises(RuntimeError):
                e.run_expert({},'test',None,None,b,None,Mock(side_effect=RuntimeError),None,Mock())
            b.select.assert_called_once_with(None)

    def test_abstain(self):
        weights={'a':{'a':2},'b':{'a':2}}
        self.assertIsNone(e.select(weights,'Just give a a a'))
        self.assertIsNone(e.select(weights,'a a a a'))
        with self.assertRaises(ValueError):e.parts({'base':'qwen'},'edit',True,'other')

    def test_mixed_layers(self):
        from pathlib import Path
        if not (e.ROOT/'manifest.json').exists():
            self.skipTest('Pilot weights absent')
        doc=e.manifest()
        for label in ('quantity','python','edit'):
            layers=e.parts(doc,label,True,doc['base'])
            self.assertEqual(len(layers),2)
            self.assertAlmostEqual(sum(weight for _,weight in layers),1)
            self.assertEqual(len(e.parts(doc,label,False,doc['base'])),1)

    def test_topic_change(self):
        old=dict(user='Give only the reversed phrase',assistant='hill rose')
        self.assertIsNone(e.prior_turn([old],'Only output the total cost of a new order.'))
