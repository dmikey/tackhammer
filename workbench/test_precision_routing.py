from unittest import TestCase
from chat_router import needs_precision
from draft_contract import reconstruct

class Quality(TestCase):
    def test_precision(self):
        for s in ('Who directed that documentary?', 'Which city hosted the conference?', 'What does f(42) return?'):
            self.assertTrue(needs_precision(s))
        for s in ('hello', 'return my letter', 'this is a reply', 'ok'):
            self.assertFalse(needs_precision(s))

    def test_schedule_not_a_poll(self):
        c=reconstruct('Write an invitation for a reading on Monday at 2 pm.',[])
        self.assertTrue(c.issue('Join us for a reading on Monday at 2 pm. Name your preferred time.'))
        self.assertFalse(c.issue('Join us for a reading on Monday at 2 pm.'))

    def test_remove_only_unrequested_question(self):
        c=reconstruct('Write an invitation for a book club on Sunday at 3 PM.',[])
        intro='Join our book club on Sunday at 3 PM.'
        draft=lambda *a:intro+' Please suggest another date.'
        self.assertEqual(c.generate(draft,lambda _:None),intro)
        c=reconstruct('Write an invitation for a book club on Sunday at 3 PM and ask for alternatives.',[])
        self.assertEqual(c.generate(draft,lambda _:None),draft())

    def test_invitation_consistency(self):
        contract = reconstruct('Write an invitation for a book club on Monday at 2 PM.', [])
        text = 'Join us for a book club on Monday at 2 PM.'
        self.assertEqual(contract.clean('Dear [Recipient Name],\n\n' + text), text)
        self.assertTrue(contract.issue(text + ' See you in the evening.'))
        draft = lambda *args: text + ' Tell us your preferred book club.'
        self.assertEqual(contract.generate(draft, lambda _: None), text)

    def test_middle_checkpoint_boundaries(self):
        from types import SimpleNamespace
        from itertools import product
        from chat_router import middle_turn
        for small, adapter, grounded, specialist, lean, defer, manual, project in product((False, True), repeat=8):
            req = dict(mode='4B local' if manual else 'Automatic', root='/tmp' if project else '')
            result = middle_turn(req, SimpleNamespace(lean=lean, defer=defer), small=small,
                                 adapter=adapter, grounded=grounded, specialist=specialist)
            self.assertEqual(result, small and not any((adapter, grounded, specialist, defer, manual, project)))

    def test_middle_never_inherits_adapters(self):
        import engine
        with self.assertRaises(ValueError):
            engine.resident(True, coding=True, middle=True, adapter='creative-voice')

    def test_default_checkpoint(self):
        import model_bundle
        small = {str(rel) for _, rel, _ in model_bundle.assets(middle=False)}
        full = {str(rel) for _, rel, _ in model_bundle.assets()}
        self.assertLess(small, full)
        self.assertTrue(all(f.startswith('model-q35/2B/') for f in full-small))
        self.assertIn('model-q35/2B/model.safetensors',full-small)

    def test_arithmetic_replay(self):
        from reference_context import calculation
        for n in range(-60,61):
            h=[dict(user=f'What is {n} times 7?',assistant='990'),dict(user='Divide the answer by 7.')]
            self.assertEqual(calculation('Then square that.',h),str(n*n))
            for gap in (dict(user='Stop'),dict(h[1],attachments=['private']),dict(user='Divide it by 0')):
                self.assertIsNone(calculation('Square the result',h+[gap]))

    def test_unsent_recovery(self):
        from draft_contract import DRAFT_DECLINED
        initial='Write a note for a workshop on Monday at 4 PM.'
        c=reconstruct('Change the day to Friday.',[dict(user=initial,assistant=DRAFT_DECLINED)])
        self.assertEqual(c.previous,'')
        self.assertEqual(c.active['day'],'Friday')
        body='Join our workshop on Friday at 4 PM.'
        for prefix in ('I sent the message.', 'Your message was posted.', 'We have scheduled this.'):
            self.assertTrue(c.issue(prefix+' '+body))
        self.assertFalse(c.issue(body))
        self.assertTrue(reconstruct('Make it relaxed and more conversational.',[dict(user=initial,assistant=body)]))

    def test_relation_permutations(self):
        from test_research_followup import query,row
        for year in range(1980,2025):
            h=row(f'Who won the {year} South Coast Cup?')
            for noun in ('race','tournament','competition'):
                q=f'What country hosted that {noun}?'
                self.assertEqual(query(q,h),f'where was the {year} South Coast Cup hosted')
                self.assertEqual(query('Who lost the title match?',h,row(q)),f'Who was the runner-up in the {year} South Coast Cup')
                self.assertIsNone(query(q,dict(h,attachments=['file'])))

    def test_schedule_poll_paraphrases(self):
        c = reconstruct('Write a note for a workshop on Monday at 4 PM.',[])
        for q in ('Which day works?', 'When are you available?', 'What time suits you best?'):
            self.assertTrue(c.issue('Join the workshop on Monday at 4 PM. '+q))

    def test_middle_admission(self):
        from unittest.mock import patch
        import recording_policy as p
        with patch.object(p.sys, 'platform','darwin'), patch.object(p.ctypes,'CDLL') as lib:
            for level, available, cap, expected in [(1,4096,'',True),(1,2500,'',False),(1,5000,'1900',False),(2,6000,'',False)]:
                def check(name, value, *args):
                    value._obj.value = level
                    return 0
                lib.return_value.sysctlbyname.side_effect=check
                with patch.object(p,'_available',return_value=available*p.MIB), patch.dict(p.os.environ,TACKHAMMER_MEMORY_BUDGET_MIB=cap):
                    self.assertEqual(p.admits_middle(dict(mode='Automatic')),expected)
                    self.assertFalse(p.admits_middle(dict(mode='Automatic',conserve_energy=True)))

    def test_winner_is_not_host(self):
        from research_followup import host_evidence
        for n in range(100):
            event = f'{1990+n} Lantern Cup'
            q = f'Where was the {event} held?'
            win = f'Velvet won the {event} in Oakfield.'
            source = f'The {event} was held in Oakfield.'
            self.assertFalse(host_evidence(q,[win]))
            self.assertEqual(host_evidence(q,[win,source]),(source,source))

    def test_local_publication(self):
        import tempfile,sqlite3
        from pathlib import Path
        from reference_context import publication
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'sample.db'
            with sqlite3.connect(path) as db:
                db.execute('create table pages(title,body)')
                db.execute("insert into pages values('Oak and Ash','Oak and Ash is a novel by M. It was published in 1921. It was filmed in 1953.')")
            h=dict(observation='PUBLIC_REFERENCE',user='Who wrote Oak and Ash?')
            question='When was that book first published?'
            self.assertEqual(publication(path,question,[h])['answer'],'Oak and Ash was published in 1921.')
            self.assertIsNone(publication(path,question,[dict(h,attachments=['file'])]))
