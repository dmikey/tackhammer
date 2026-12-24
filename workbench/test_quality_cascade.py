import unittest
from option_math import compare


class Cascade(unittest.TestCase):
    def test_compare_exact_prices_and_normalize_duration(self):
        for symbol in '$€£':
            for amount in range(2,21):
                rows=f'Velo: {symbol}{amount}.50, 2 hours. Metro: {symbol}{amount+1}.25, 90 minutes.'
                self.assertIn(f'{symbol}0.75 less',compare(rows+' Which is cheaper?',[]))
                self.assertEqual(compare('Which one qualifies within 90 minutes?',[{'user':rows}]),
                                 'Metro (90 minutes) meets the deadline.')
                self.assertIn('None',compare('Which one qualifies within 1 hour?',[{'user':rows}]))
        self.assertIn('same',compare('Red is £4 for 1 day. Blue is £4 for 2 days. Which is cheaper?',[]))

    def test_skip_ambiguous_or_stale_values(self):
        rows='Alpha: $9, 25 minutes. Beta: $2, 30 minutes.'
        for text in ('Which is cheaper if there is a discount?', 'Which phone is faster?', 'Which is cheapest in Munich?',
                     'Which one is faster and cheaper?', 'Which one is cheaper after fees?', 'Which one is cheaper? Explain.',
                     'Which one is cheaper? Gamma costs $8.', 'What is the deadline within 2 hours?'):
            self.assertIsNone(compare(text,[dict(user=rows)]),text)
        for msg in (dict(user=rows,attachments=['doc']),dict(user=rows,outcome='needs-work'),
                    dict(user=rows.replace('$2','£2')),dict(user=rows.replace('Beta','Alpha'))):
            self.assertIsNone(compare('Which one is cheaper?',[msg]))

    def test_revision_intent(self):
        from chat_router import revises_facts
        for text in ('What if the roles are reversed?', 'Swap them. Which fits?', 'Actually, is that still enough?'):
            self.assertTrue(revises_facts(text,dict(user='Earlier conditions')))
            self.assertFalse(revises_facts(text,None))

    def test_safe_text_styles(self):
        from artifact_tool import replace_copy
        source='<!doctype html><html><head><title>Event</title></head><body><p>Launch</p><span>Later</span></body></html>'
        self.assertIn('24px',replace_copy(source,'Launch','Launch',{'font-size':'24px'}))
        for style in ({'color':'red;display:none'},{'font-size':'400px'},{'font-weight':'normal'}, {'opacity':'0'}):
            with self.assertRaises(ValueError):
                replace_copy(source,'Launch','Launch',style)

    def test_keep_current_topic_only(self):
        from chat_router import current_thread
        req=dict(history=[dict(user='Help with a deck'),dict(user='New topic. Compare two cameras.')],main_history=[dict(user='Slide title')])
        self.assertEqual(current_thread(req,'Switch gears. Who led?')['history'],[])
        self.assertEqual(current_thread(req,'What if I swap the lenses?')['history'],req['history'][1:])
        self.assertIs(current_thread(req,'Back to my earlier deck.'),req)
        self.assertEqual(len(req['history']),2)

    def test_warm_middle_never_ignores_cap_or_pressure(self):
        from unittest.mock import patch
        import recording_policy as policy
        req={'mode':'Automatic'}
        class Host:
            level=1
            def sysctlbyname(self,key,target,*args):
                target._obj.value=self.level
                return 0
        host=Host()
        with patch.object(policy.sys,'platform','darwin'), patch.object(policy.ctypes,'CDLL',return_value=host), \
                patch.object(policy,'_host_headroom',return_value=1900*policy.MIB), \
                patch.dict(policy.os.environ,TACKHAMMER_MEMORY_BUDGET_MIB='3200'):
            self.assertFalse(policy.admits_middle(req))
            self.assertTrue(policy.admits_middle(req,resident_bytes=1024*policy.MIB))
            host.level=2
            self.assertFalse(policy.admits_middle(req,resident_bytes=1024*policy.MIB))
            host.level=1
            policy.os.environ['TACKHAMMER_MEMORY_BUDGET_MIB']='2815'
            self.assertFalse(policy.admits_middle(req,resident_bytes=1024*policy.MIB))

    def test_discourse_markers_are_not_task_instructions(self):
        from chat_router import topic_content
        self.assertEqual(topic_content("New topic. How wide?"),"How wide?")
        for text in ("Start over with blue.", "New subject: /files", "Forget that"):
            self.assertEqual(topic_content(text),text)

    def test_assignment_changes_keep_a_quality_floor(self):
        from chat_router import reassigns_facts, revises_facts
        import engine
        from types import SimpleNamespace
        from unittest.mock import patch
        req=dict(mode='Automatic',operation='chat',root='',_fixture_hits=[],
                 history=[dict(user='Ana owns the van. Kai owns the bicycle.',assistant='Ana owns the van.')],
                 instruction='If they traded vehicles, who owns the van now?')
        self.assertTrue(reassigns_facts(req['instruction']))
        self.assertFalse(revises_facts('Actually, what time is it?', req['history'][0]))
        with patch('turn_policy.budget',return_value=SimpleNamespace(defer=False,lean=True,context=2,memories=1)), \
                patch('recording_policy.admits_middle',return_value=True), \
                patch.object(engine,'coding_path',return_value=__file__), \
                patch.object(engine,'resident',side_effect=AssertionError('unsafe fallback')):
            self.assertEqual(engine.local_chat(req)['response_state'],'blocked')

    def test_parallel_predicates(self):
        from chat_router import exchanged_state
        source='Nova is amber and Vega is green. Which one is green?'
        new=exchanged_state(source,'Swap their colors. Which is green now?')
        self.assertIn('Nova is green. Vega is amber.',new)
        more=exchanged_state(source+' Answer in one sentence.', 'Actually, the two objects have exchanged their colors. Which is green and why?')
        self.assertIn('Nova is green. Vega is amber.',more)
        self.assertIn('Answer in one sentence.',more)
        for text in ('Do not swap them. Which is green?', 'If they swapped roles, what next?', 'What is green?'):
            self.assertIsNone(exchanged_state(source,text))
