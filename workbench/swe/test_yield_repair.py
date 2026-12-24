import unittest
from unittest.mock import Mock,call
from lite300 import yield_for_chat

class ModelAdmission(unittest.TestCase):
    def test_no_foreground_keeps_warm(self):
        m=Mock()
        m.slot.foreground_waiting.return_value=False
        yield_for_chat(m.slot,m.unload)
        self.assertEqual(m.mock_calls,[call.slot.foreground_waiting()])
    def test_yield_after_operation(self):
        m=Mock()
        m.slot.foreground_waiting.return_value=True
        yield_for_chat(m.slot,m.unload)
        self.assertEqual(m.mock_calls,[call.slot.foreground_waiting(),call.unload(),call.slot.release(),call.slot.acquire()])
    def test_no_unlock_on_failed_unload(self):
        m=Mock()
        m.unload.side_effect=RuntimeError('busy')
        with self.assertRaises(RuntimeError):yield_for_chat(m.slot,m.unload)
        m.slot.release.assert_not_called()

class PartialDecode(unittest.TestCase):
    def test_checkpoint_preserves_ids_and_budget(self):
        import sys
        from unittest.mock import patch
        from contrast_retry import local_ask
        engine=Mock()
        tok=Mock()
        tok.decode.side_effect=lambda ids:str(ids)
        engine.decoded.side_effect=lambda s:s
        engine.resident.side_effect=[(object(),tok),(object(),tok)]
        run=Mock()
        def generate(model,tokenizer,messages,mode,limit,prompt_ids,emit):
            if limit==16:
                self.assertIs(emit(list(range(8))),False)
                return dict(ids=list(range(8)),seconds=1)
            self.assertEqual(limit,8)
            self.assertEqual(prompt_ids,[99]+list(range(8)))
            return dict(ids=[8],seconds=2)
        run.generate.side_effect=generate
        gate=Mock()
        metrics=[]
        with patch.dict(sys.modules,{'run':run,'engine':engine,'inference.collect':Mock(encode=lambda *a:[99])}):
            answer=local_ask(metrics,checkpoint=gate)('task','source',16)
        self.assertEqual(answer,str(list(range(9))))
        self.assertEqual(gate.call_count,2)
        self.assertEqual(metrics[0]['generated'],9)

class GuestAdmission(unittest.TestCase):
    def test_vm_leaves_model_free_even_on_failure(self):
        from harness import prediction_owner,without_residency
        import tempfile
        from model_slot import ModelSlot
        with tempfile.TemporaryDirectory() as tmp:
            coding,chat=ModelSlot(tmp),ModelSlot(tmp)
            coding.acquire()
            unload=Mock()
            @without_residency
            def guest():
                self.assertFalse(chat.occupied())
                chat.acquire(foreground=True)
                chat.release()
                raise TimeoutError()
            try:
                with prediction_owner(coding,unload), self.assertRaises(TimeoutError):
                    guest()
                self.assertTrue(chat.occupied())
                unload.assert_called_once()
            finally:
                coding.release()

class PairStopTests(unittest.TestCase):
    def decode(self, text, pair=True, prime=False):
        import sys
        from unittest.mock import patch
        from contrast_retry import local_ask
        engine,run,tok = Mock(),Mock(),Mock()
        tok.decode.side_effect = ''.join
        tok.encode.return_value=[77]
        engine.decoded.side_effect=lambda s:s
        engine.resident.return_value = object(),tok
        def generate(*args,emit=None,**kwargs):
            tokens = []
            for c in text:
                tokens.append(c)
                if emit and emit(tokens) is False:
                    break
            return dict(ids=tokens, seconds=1)
        run.generate.side_effect = generate
        metrics=[]
        with patch.dict(sys.modules,{'run':run,'engine':engine,'inference.collect':Mock(encode=lambda *a:[99])}):
            answer=local_ask(metrics,prime_anchor=prime)('task','source',len(text),pair=pair)
        return answer,metrics[0]

    def test_invalid_protocol_yields_immediately(self):
        for line in ('I suggest this','Sorry','No change'):
            result,stats=self.decode(line+'\n'+'x'*120)
            self.assertEqual(result,'')
            self.assertEqual(stats['generated'],len(line)+1)
            self.assertEqual(stats['stop'],'invalid_header')
        self.assertEqual(self.decode('OUTSIDE\nMore explanation')[0],'OUTSIDE')

    def test_valid_alternatives_keep_decoding(self):
        from contrast_retry import impossible_header
        for line in ['EDIT 3 7','edit 3-7','```python','-return x','OLD: return x']:
            self.assertFalse(impossible_header(line,True))

    def test_priming_preserves_generated_source(self):
        result,stats=self.decode('a = x\nNEW: a = x+1\nMore',prime=True)
        self.assertEqual(result,'OLD: a = x\nNEW: a = x+1')
        self.assertEqual(stats['prompt'],2)
        self.assertEqual(self.decode('OUTSIDE\n',prime=True)[0],'OUTSIDE')
        self.assertEqual(self.decode('a = x\nNEW: a = x+',prime=True)[0],'')

    def test_complete_pair_stops_before_repetition(self):
        text = 'OLD: a = value\nNEW: a = value + 2'
        answer,metrics = self.decode((text+'\n')*5)
        self.assertEqual(answer,text)
        self.assertEqual(metrics['generated'],len(text)+1)

    def test_numbered_pair_with_trailing_repeat(self):
        pair='3|def render(value, digits=2):\n8|return round(value, digits)'
        self.assertEqual(self.decode((pair+'\n')*3,'numbered')[0],pair)
        self.assertEqual(self.decode(pair,'numbered')[0],'')

    def test_incomplete_or_wrong_protocol_rejected_at_limit(self):
        for text in ('OLD: a\nNEW: b', 'OLD: x\nNEW: \n', 'Intro\nOLD: a\nNEW: b\n'):
            self.assertEqual(self.decode(text)[0],'')
        self.assertEqual(self.decode('OLD: a\nNEW: b\n',False)[0],'')

class CooperativeTurnTests(unittest.TestCase):
    def test_priority_and_wait_accounting(self):
        from lite300 import CooperativeTurn
        now=[0]
        slot,unload=Mock(active=None),Mock()
        def acquire():
            now[0]+=2
            slot.active=True
        slot.acquire.side_effect=acquire
        slot.release.side_effect=lambda:setattr(slot,'active',None)
        slot.foreground_waiting.return_value=False
        slot.waiting.return_value=True
        turn=CooperativeTurn(slot,unload,clock=lambda:now[0])
        turn.acquire()
        turn()
        unload.assert_not_called()
        now[0]+=13
        turn()
        self.assertEqual(unload.call_count,1)
        slot.foreground_waiting.return_value=True
        turn()
        self.assertEqual(turn.metrics(),{'queue_seconds':6,'vm_seconds':0.,'handoffs':2})

    def test_wait_is_not_active_repair_time(self):
        from lite300 import CooperativeTurn
        from swe_agent import RepairAgent,DefaultAgent
        from unittest.mock import patch
        from types import SimpleNamespace
        now=[0]
        slot=Mock(active=None)
        def acquire():
            now[0]+=205
        slot.acquire.side_effect=acquire
        turn=CooperativeTurn(slot,Mock(),clock=lambda:now[0])
        start=turn.active_time()
        turn.acquire()
        now[0]+=8
        self.assertEqual(turn.active_time()-start,8)
        agent=object.__new__(RepairAgent)
        agent.config=SimpleNamespace(wall_time_limit_seconds=180)
        agent.active_limit=180
        agent.queue_delay=lambda:turn.wait_seconds
        with patch.object(DefaultAgent,'query',return_value={}) as query:
            agent.query()
            agent.query()
            self.assertEqual(query.call_count,2)
        self.assertEqual(agent.config.wall_time_limit_seconds,385)
