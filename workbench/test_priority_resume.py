import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from memory_resume import wait_ready
from model_slot import ModelSlot

class ActiveResume(unittest.TestCase):
    def test_steer_while_training_still_owns_slot(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,IMPULSE_STUDIO_TELEMETRY=tmp+'/status'):
            chat,owner=ModelSlot(tmp),ModelSlot(tmp)
            waiting=threading.Event()
            results=[]
            with owner:
                worker=threading.Thread(target=lambda:results.append(wait_ready(
                    dict(operation='chat',_interactive=True,steerable=True),
                    lambda:True,'large',lambda s:None,slot=chat,on_wait=waiting.set,timeout=None)))
                worker.start()
                try:
                    self.assertTrue(waiting.wait(2))
                    self.assertTrue(owner.foreground_waiting())
                    Path(tmp,'status.steer').touch()
                    worker.join(.75)
                    self.assertFalse(worker.is_alive())
                    self.assertFalse(owner.waiting())
                finally:
                    owner.release()
                    worker.join(2)
            self.assertEqual(results,[False])
            self.assertIsNone(chat.active)

    def test_initial_chat_can_be_redirected_and_reused(self):
        from model_slot import ChatInterrupted
        with tempfile.TemporaryDirectory() as tmp:
            chat,owner=ModelSlot(tmp),ModelSlot(tmp)
            chat.steer_path=Path(tmp,'redirect')
            with owner:
                with self.assertRaises(ChatInterrupted):
                    chat.acquire(chat.steer_path.touch,foreground=True)
                self.assertFalse(owner.waiting())
                self.assertIsNone(chat.active)
            chat.steer_path=None
            with chat:self.assertIsNotNone(chat.active)

    def test_auto_recovers_without_waiving_required_model(self):
        from memory_resume import admission_probe
        from turn_policy import Budget
        t=[0]
        state=[Budget(True,False,2,1)]
        def probe(required):
            return admission_probe(lambda:state[0],required=required,preferred=True,clock=lambda:t[0])
        auto,heavy=probe(False),probe(True)
        self.assertFalse(auto())
        t[0]=6
        self.assertEqual(auto(),'compact')
        self.assertFalse(heavy())
        state[0]=Budget(True,True,2,1)
        self.assertFalse(auto())
        state[0]=Budget(False,False,4,3)
        self.assertEqual(auto(),'4B')
        self.assertEqual(heavy(),'4B')

    def test_optional_upgrade_keeps_an_available_compact_slot(self):
        from unittest.mock import Mock
        from turn_policy import foreground_budget,Budget
        for optional,release in [(True,False),(False,True)]:
            slot=Mock(active=None)
            req=dict(mode='4B local',operation='chat',_interactive=True,_auto_upgrade=optional)
            with patch('turn_policy.budget',return_value=Budget(True,False,2,1)):
                foreground_budget(req,0,slot,lambda _:None,prefer_large=True)
            self.assertEqual(slot.release.called,release)
