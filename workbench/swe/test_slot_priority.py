import tempfile
import threading
import time
import unittest
from model_slot import ModelSlot


class Priority(unittest.TestCase):
    def test_chat_overtakes_already_waiting_background(self):
        with tempfile.TemporaryDirectory() as tmp:
            owner = ModelSlot(tmp)
            owner.acquire()
            order = []
            def contender(label):
                slot = ModelSlot(tmp)
                slot.acquire(foreground=label=='chat')
                order.append(label)
                time.sleep(.025)
                slot.release()
            workers = []
            try:
                for label,ready in [('batch',owner.waiting),('chat',owner.foreground_waiting)]:
                    worker=threading.Thread(target=contender,args=(label,),daemon=True)
                    workers.append(worker)
                    worker.start()
                    limit=time.monotonic()+1
                    while not ready() and time.monotonic()<limit:time.sleep(.002)
                    self.assertTrue(ready())
                    time.sleep(.02)
            finally:
                owner.release()
            for worker in workers:worker.join(2)
            self.assertEqual(order,['chat','batch'])

class IdleHandoff(unittest.TestCase):
    def test_pending_input_keeps_warm_model(self):
        import socket
        with tempfile.TemporaryDirectory() as tmp:
            owner=ModelSlot(tmp)
            read,write=socket.socketpair()
            with read,write,owner,owner._open('waiting') as waiting:
                import fcntl
                fcntl.flock(waiting,fcntl.LOCK_SH)
                write.sendall(b'next\n')
                self.assertTrue(owner.wait_for_input(read,lambda:self.fail('unloaded ready chat'),timeout=.2))
                self.assertIsNotNone(owner.active)

    def test_idle_yields_while_listening(self):
        import socket
        with tempfile.TemporaryDirectory() as tmp:
            owner=ModelSlot(tmp)
            read,write=socket.socketpair()
            events=[]
            def worker():
                time.sleep(.02)
                with ModelSlot(tmp):
                    events.append('batch')
                    write.sendall(b'next\n')
            with read,write,owner:
                thread=threading.Thread(target=worker)
                thread.start()
                self.assertTrue(owner.wait_for_input(read,lambda:events.append('unload'),timeout=.25))
                thread.join(1)
                self.assertEqual(events,['unload','batch'])
                self.assertIsNone(owner.active)

class ActionHandoff(unittest.TestCase):
    def test_between_generation_calls(self):
        from unittest.mock import Mock,patch
        import sys,weakref
        from contrast_retry import local_ask
        class Handle: pass
        references=[]
        events=[]
        def acquire(*args,**kwargs):
            events.append('load')
            h=Handle()
            references.append(weakref.ref(h))
            return h,Mock()
        def checkpoint():
            self.assertTrue(all(r() is None for r in references))
            events.append('check')
        engine=Mock(resident=acquire)
        engine.decoded.return_value='ok'
        run=Mock()
        run.generate=lambda *a, **kw: dict(ids=[1],seconds=.1)
        collect=Mock()
        collect.encode.return_value=[1,2]
        with patch.dict(sys.modules,{'engine':engine,'run':run,'inference.collect':collect}):
            ask=local_ask([],checkpoint=checkpoint)
            for _ in range(2):
                self.assertEqual(ask('task','data',10),'ok')
        self.assertEqual(events,['check','load','check','load'])
