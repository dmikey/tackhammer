import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import engine, repair_advisor as advisor

class RepairAdvisorTests(unittest.TestCase):
    def test_guidance_and_unload(self):
        events=[]
        for answer in ('guard','abstain',ValueError('bad model')):
            bank=SimpleNamespace(active=engine.HOME/advisor.PACKAGE,original={'q':object()})
            with patch.object(engine,'active_bank',bank), patch.object(engine,'resident',return_value=(None,None)) as load, \
                 patch('swe.residual_head.predict',side_effect=[answer]) as predict, \
                 patch('swe.observation_gate.apply',side_effect=lambda x,*_:x), patch.object(advisor,'verify'):
                hint=advisor.advise('app.py','Fix bounds','if count > limit:',events.append)
                self.assertEqual(bool(hint),answer=='guard')
                self.assertEqual(load.call_args_list[0].kwargs,dict(adapter='repair-contrast'))
                self.assertEqual(load.call_args_list[-1].kwargs,{})
                self.assertEqual(load.call_count,2)
                self.assertIn('if count > limit:',predict.call_args.args[2])
        self.assertEqual(events[0],'Qwen3 repair LoRA · guard')
        self.assertIn('unavailable',events[-1])

    def test_untrusted_package_never_loaded(self):
        with patch.object(advisor,'verify',side_effect=ValueError()),patch.object(engine,'resident') as load:
            self.assertEqual(advisor.advise('a.py','Fix a','x',lambda _:None),'')
            load.assert_not_called()

    def test_language_routing_and_isolation(self):
        from polyglot_line import LANGUAGES
        import engineering, workspace
        self.assertEqual(len(set(LANGUAGES.values())),20)
        for ext, language in LANGUAGES.items():
            with self.subTest(extension=ext):
                self.assertIn('.'+ext,workspace.EXTENSIONS)
                if ext=='py': continue
                filename='example.'+ext
                self.assertTrue(engineering.use_focused(filename,'n < limit','Repair the boundary',{}))
                self.assertFalse(engineering.use_focused(filename,'n < limit','Repair the boundary',{'handoffs':['other']}))
                bank=SimpleNamespace(active=engine.HOME/advisor.MULTILINGUAL,original={'q':object()})
                with patch.object(engine,'active_bank',bank), patch.object(engine,'resident',return_value=(None,None)) as load, \
                     patch('swe.residual_head.predict',return_value='callee'), \
                     patch('swe.observation_gate.apply',side_effect=lambda x,*_:x), patch.object(advisor,'verify'):
                    events=[]
                    self.assertEqual(advisor.advise(filename,'Fix call','value = transform(arg)',events.append),advisor.HINTS['callee'])
                    self.assertEqual(load.call_args_list[0].kwargs,dict(adapter='repair-multilingual'))
                    self.assertEqual(load.call_args_list[-1].kwargs,{})
                    self.assertIn(language,events[0])
        with patch.object(engine,'resident') as load:
            self.assertEqual(advisor.advise('notes.md','Fix spelling','x',self.fail),'')
            load.assert_not_called()
