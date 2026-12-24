import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from memory_resume import wait_ready


class ResumeTests(unittest.TestCase):
    def wait(self,states,**options):
        elapsed=[0]
        logs=[]
        def sleep(n):
            elapsed[0]+=n
        ok=wait_ready(dict(operation='chat',_interactive=True,**options),iter(states).__next__,
                      '4B',logs.append,timeout=5,clock=lambda:elapsed[0],sleep=sleep)
        return ok,logs,elapsed[0]

    def test_required_chat_waits_past_old_deadline(self):
        elapsed=[0]
        def sleep(n): elapsed[0]+=n
        self.assertTrue(wait_ready(dict(operation='chat',_interactive=True),
            lambda:elapsed[0]>=200,'local',lambda _:None,timeout=None,
            clock=lambda:elapsed[0],sleep=sleep))
        self.assertEqual(elapsed[0],201)

    def test_steer_during_reacquisition(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,IMPULSE_STUDIO_TELEMETRY=tmp+'/status'):
            class Slot:
                active=True
                def release(self): self.active=False
                def acquire(self,*args,**kw):
                    self.active=True
                    Path(tmp,'status.steer').touch()
            slot=Slot()
            self.assertFalse(wait_ready(dict(operation='chat',_interactive=True,steerable=True),
                lambda:True,'local',lambda _:None,slot=slot,timeout=None,sleep=lambda _:None))
            self.assertFalse(slot.active)

    def test_flapping_pressure(self):
        ok,logs,t=self.wait([True,False,False,True,True])
        self.assertTrue(ok)
        self.assertEqual(t,4)
        self.assertEqual(len(logs),2)

    def test_timeout_and_background(self):
        self.assertFalse(self.wait([False]*5)[0])
        self.assertFalse(self.wait([],scheduled_delivery=True)[0])
        self.assertFalse(self.wait([],conserve_energy=True)[0])

    def test_steering(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,IMPULSE_STUDIO_TELEMETRY=tmp+'/status'):
            Path(tmp,'status.steer').touch()
            self.assertFalse(self.wait([],steerable=True)[0])

    def test_ceiling_only_lowers(self):
        from recording_policy import capped,MIB
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,TACKHAMMER_MEMORY_CEILING_FILE=tmp+'/limit',TACKHAMMER_MEMORY_BUDGET_MIB='3600'):
            p=Path(tmp,'limit')
            for n,want in [('900',900),('8192',3600),('bad',0)]:
                p.write_text(n)
                self.assertEqual(capped(5000*MIB),want*MIB)
            p.write_text('8192')
            self.assertEqual(capped(800*MIB),800*MIB)

    def test_resume_does_not_repeat_discovery(self):
        import engine
        from turn_policy import Budget
        class ReachedInference(Exception):
            pass
        request=dict(mode='4B local',operation='chat',_interactive=True,root='',
                     instruction='Suggest a quiet afternoon activity.')
        lean=Budget(True,False,2,1)
        full=Budget(False,False,4,3)
        with patch('inspection.inspect',return_value=(None,[])) as inspect, \
                patch('turn_policy.budget',side_effect=[lean,lean,full,full]), \
                patch('engine.active_runtime',None),patch('engine.coding_path',return_value=Path('model')), \
                patch('engine.activity') as activity,patch('memory_resume.wait_ready',wraps=self.immediate), \
                patch('engine.resident',side_effect=ReachedInference) as load:
            engine._handle(request,synthesize=True)
            inspect.assert_called_once()
            load.assert_called_once()
            self.assertFalse(load.call_args.args[0])
            self.assertEqual(sum('resuming' in call.args[1] for call in activity.call_args_list),1)

    @staticmethod
    def immediate(request,ready,label,report,**options):
        return wait_ready(request,ready,label,report,sleep=lambda _:None,**options)

class HeavyMemoryTests(unittest.TestCase):
    def test_heavy_only_spends_reserve_under_normal_pressure(self):
        from recording_policy import chat_capacity, MIB
        def choose(mib,level=1,heavy=True):
            return chat_capacity(True,mib*MIB,level,True,heavy)
        self.assertEqual(choose(3455).model,'0.8B')
        self.assertEqual(choose(3456).model,'4B')
        self.assertEqual(choose(3456).retain,0)
        self.assertFalse(choose(3456).delegate)
        self.assertEqual(choose(3456,heavy=False).model,'0.8B')
        self.assertEqual(choose(3584,heavy=False).model,'4B')
        self.assertEqual(choose(8192,2).model,'0.8B')
        self.assertEqual(choose(8192,4).model,'defer')

    def test_auto_upgrades_do_not_inherit_heavy_reserve(self):
        from turn_policy import budget
        base=dict(mode='4B local',_interactive=True,_chat_operation='chat')
        with patch('recording_policy.budget') as capacity:
            for extra,want in [({},True),({'_auto_upgrade':True},False),
                               ({'scheduled_delivery':True},False),({'_chat_operation':'artifact'},False)]:
                budget(dict(base,**extra))
                self.assertEqual(capacity.call_args.kwargs['heavy'],want)

    def test_timeout_has_distinct_terminal_event(self):
        success,logs,_=ResumeTests().wait([False]*5)
        self.assertFalse(success)
        self.assertEqual(logs,['Waiting for memory · 4B','Memory wait timed out · 4B'])

    def test_resume_uses_sample_that_was_admitted(self):
        from memory_resume import wait_choice
        values=iter([None,'2B','4B','4B',None])
        events=[]
        choice=wait_choice(dict(operation='chat',_interactive=True),values.__next__,
                           'larger model',events.append,sleep=lambda _:None)
        self.assertEqual(choice,'4B')
        self.assertIsNone(next(values))
        self.assertEqual(len(events),2)

class ForegroundHandoff(unittest.TestCase):
    def test_remeasure_after_yield(self):
        from unittest.mock import Mock
        from turn_policy import foreground_budget,Budget
        for op in ['side','chat']:
            events=[]
            slot=Mock(active=None)
            slot.acquire.side_effect=lambda callback,foreground:callback()
            request=dict(_interactive=True,operation=op,mode='Automatic')
            with patch('turn_policy.budget',side_effect=[Budget(True,False,2,1),Budget(False,False,4,3)]):
                choice=foreground_budget(request,0,slot,events.append,prefer_large=True)
            self.assertFalse(choice.lean)
            self.assertEqual(len(events),2)
            self.assertTrue(slot.acquire.call_args.kwargs['foreground'])

    def test_preferred_model_cache_tradeoff(self):
        from turn_policy import foreground_budget
        base=dict(mode='Automatic',operation='chat',_interactive=True)
        with patch('turn_policy.compact_host',return_value=False),patch('recording_policy.budget') as cap:
            for extra,want in [({},True),({'conserve_energy':True},False),({'scheduled_delivery':True},False),({'operation':'artifact'},False)]:
                foreground_budget(dict(base,**extra),0,None,self.fail,prefer_large=True)
                self.assertEqual(cap.call_args.kwargs['heavy'],want)

class SlotAdmission(unittest.TestCase):
    def test_recheck_after_reacquiring(self):
        from unittest.mock import Mock
        slot=Mock()
        samples=iter([True,True,False,True,True,True])
        logs=[]
        self.assertTrue(wait_ready(dict(operation='side',_interactive=True),samples.__next__,'2B',logs.append,slot=slot,sleep=lambda _:None))
        self.assertEqual(slot.release.call_count,2)
        self.assertEqual(slot.acquire.call_count,2)
        self.assertEqual(len(logs),2)

class PriorityChatTests(unittest.TestCase):
    def test_quality_preference_is_interactive(self):
        from turn_policy import quality_chat
        req=dict(mode='Automatic',operation='chat',_interactive=True)
        for operation in ('chat','side'):
            self.assertTrue(quality_chat(dict(req,operation=operation)))
        for extra in (dict(scheduled_delivery=True),dict(conserve_energy=True),
                      dict(_interactive=False),dict(mode='Literal'),dict(operation='artifact')):
            self.assertFalse(quality_chat(dict(req,**extra)))

    def test_busy_weights_do_not_hide_available_memory(self):
        from unittest.mock import Mock
        slot=Mock()
        slot.occupied.return_value=True
        now=[0]
        def sleep(n):
            now[0]+=n
            self.assertLess(now[0],8)
        ok=wait_ready(dict(operation='chat',_interactive=True),lambda:slot.acquire.called,
                      '4B',lambda _:None,slot=slot,timeout=None,clock=lambda:now[0],sleep=sleep)
        self.assertTrue(ok)
        slot.acquire.assert_called_once_with(None,foreground=True)

    def test_failed_probe_releases_slot(self):
        from unittest.mock import Mock
        slot=Mock()
        now=[0]
        def sleep(n): now[0]+=n
        def ready():
            if now[0]>6: raise InterruptedError
            return False
        with self.assertRaises(InterruptedError):
            wait_ready(dict(operation='chat',_interactive=True),ready,'4B',lambda _:None,
                       slot=slot,timeout=None,clock=lambda:now[0],sleep=sleep)
        self.assertEqual(slot.release.call_count,2)

    def test_recheck_even_if_first_sample_had_room(self):
        from unittest.mock import Mock
        from turn_policy import foreground_budget,Budget
        slot=Mock(active=None)
        req=dict(mode='4B local',operation='chat',_interactive=True)
        with patch('turn_policy.budget',side_effect=[Budget(False,False,4,3),Budget(True,True,2,1)]):
            self.assertTrue(foreground_budget(req,0,slot,self.fail,prefer_large=True).defer)
        slot.release.assert_called_once()
