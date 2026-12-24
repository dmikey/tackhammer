import unittest
from tiny_policy_verify import reconstruct, echoed
from unittest.mock import Mock


class DraftTest(unittest.TestCase):
    def setUp(self):
        self.request='Write a one-sentence invitation for a chess match in Bath on Monday at noon.'
        self.history=[dict(user=self.request, assistant='See you at noon on Monday in Bath for a chess match!')]

    def test_correction(self):
        b=reconstruct('Move it to Wednesday.',self.history)
        self.assertFalse(b.check('Join our chess match in Bath on Wednesday at noon!'))
        self.assertTrue(b.check('Join our chess match in Bath on Wednesday!'))
        self.assertTrue(b.check('Join our chess match in Bath on Wednesday and Monday at noon!'))
        self.assertTrue(b.check('Join our chess match in Bath on Wednesday at noon! Bring a friend.'))

    def test_fresh_topic(self):
        self.assertIsNone(reconstruct('When was the first match?',self.history))
        self.assertIsNone(reconstruct('Make it brighter.',self.history+[dict(user='Who was first?')]))
        self.assertIsNone(reconstruct('Make it playful.',[dict(self.history[0],pending_tool='send')]))
        self.assertIsNone(reconstruct('Draft an invitation and send it by Monday.',[]))
        self.assertIsNone(reconstruct('Write a 200-word notice about the event.',[]))

    def test_negative_constraint(self):
        b=reconstruct('Draft a caption for the book fair. Include "North Wind" and avoid "free".',[])
        self.assertFalse(b.check('North Wind hosts the book fair.'))
        self.assertTrue(b.check('Free book fair by North Wind.'))
        self.assertTrue(b.check('October book fair.'))

    def test_count(self):
        b=reconstruct('Write a five-word headline for a spring sale.',[])
        self.assertFalse(b.check('Our spring sale starts today!'))
        self.assertTrue(b.check('Our spring sale starts!'))

    def test_repair(self):
        b=reconstruct('Make it friendlier.',self.history)
        good='Join the chess match in Bath on Monday at noon!'
        draft=Mock(side_effect=['Make it friendlier.',self.history[0]['assistant'],good])
        self.assertEqual(b.generate(draft,Mock()),good)
        self.assertEqual(draft.call_count,3)
        self.assertIn(self.request,draft.call_args.args[1])

    def test_budget(self):
        b=reconstruct(self.request,[])
        draft=Mock(return_value='See you at noon.')
        self.assertIsNone(b.generate(draft,Mock()))
        self.assertEqual(draft.call_count,3)

    def test_repeated(self):
        self.assertTrue(echoed('Look up! Look up!',[]))
        self.assertTrue(echoed('Please make this longer!', ['please make this longer']))
        self.assertFalse(echoed('A rose is a rose.',[]))

class EchoTest(unittest.TestCase):
    def test_copy(self):
        from tiny_policy_verify import repeated_reply,repair_echo
        text='The lead singer of that band is Elena.'
        h=[dict(assistant=text)]
        self.assertTrue(repeated_reply('Who sings?',text,h))
        self.assertFalse(repeated_reply('Repeat it.',text,h))
        self.assertEqual(repair_echo('Who sings?',text,h,Mock(return_value='Elena.')),'Elena.')
        self.assertEqual(repair_echo('Who sings?',text,h,Mock(return_value='Alex.')),text)

    def test_clock(self):
        b=reconstruct('Write a six-word notice for puppy school on Sunday.',[])
        self.assertTrue(b.check('Puppy school meets this Sunday at noon.'))
        self.assertFalse(b.check('Puppy school starts this coming Sunday.'))

    def test_constrained_repair(self):
        b=reconstruct('Write a seven-word invitation to the science fair on Tuesday.',[])
        self.assertEqual(b.generate(Mock(return_value='We will attend the science fair on Tuesday.'),Mock()),
                         "We'll attend the science fair on Tuesday.")

    def test_relational_answer(self):
        text='Pace is the editor of Prism.'
        h=[dict(user='And Prism?',assistant=text)]
        self.assertEqual(repair('Which one is edited by Pace?',text,h),'Prism.')
        self.assertEqual(repair('Which one is Pace?',text,[dict(user='What?',assistant=text)]),text)

    def test_budgeted_composition(self):
        b=reconstruct('Write a ten-word invitation to a dance workshop on Wednesday at noon.',[])
        self.assertEqual(b.assemble(b.event_line(),'Learn to dance!'),'A dance workshop on Wednesday at noon — Learn to dance!')
        self.assertIsNone(b.assemble(b.event_line(),'Join on Tuesday!'))

    def test_date_only(self):
        h=[dict(user='Write a one-sentence notice for bird watching on Thursday at noon.',
                assistant='Meet for bird watching on Thursday at noon.')]
        b=reconstruct('Move it to Tuesday.',h)
        self.assertEqual(b.generate(Mock(side_effect=AssertionError),Mock()),
                         'Meet for bird watching on Tuesday at noon.')


def repair(q,text,h):
    from tiny_policy_verify import repair_echo
    return repair_echo(q,text,h,Mock(return_value='Pace'))

class PermutationTests(unittest.TestCase):
    def test_weekday_edits(self):
        import calendar
        for original in calendar.day_name:
            for replacement in calendar.day_name:
                if original==replacement: continue
                for clock in ('noon','8pm','13:30'):
                    request=f'Write a one-sentence announcement for the seed exchange in Hull on {original} at {clock}.'
                    old=f'Please join us for the seed exchange in Hull on {original} at {clock}.'
                    history=[dict(user=request,assistant=old)]
                    brief=reconstruct(f'Move it to {replacement}.',history)
                    good=old.replace(original,replacement)
                    self.assertFalse(brief.check(good))
                    for bad in (old,good.replace(clock,'midnight'),good.replace('Hull','Bath'),
                                good.replace('seed','ticket'),good+' '+old):
                        self.assertTrue(brief.check(bad))
                    self.assertEqual(brief.generate(Mock(side_effect=AssertionError),Mock()),good)

    def test_word_limits(self):
        for words in range(7,31):
            request=f'Write a {words}-word caption about tidal pools.'
            body='Tidal pools '+' '.join('shell'+str(i) for i in range(words-2))+'.'
            b=reconstruct(request,[])
            self.assertFalse(b.check(body))
            self.assertTrue(b.check(body+' Extra.'))
            self.assertTrue(b.check(' '.join(body.split()[:-1])))

    def test_latest_correction_wins(self):
        q='Draft an invitation for a dance party on Friday at 7pm.'
        rows=[dict(user=q,assistant='Join our dance party on Friday at 7pm.'),
              dict(user='Move it to Sunday.',assistant='Join our dance party on Sunday at 7pm.')]
        b=reconstruct('Change it to Monday.',rows)
        self.assertFalse(b.check('Join our dance party on Monday at 7pm.'))
        for old in ('Sunday','Friday'):
            self.assertTrue(b.check('The dance party is on Monday at 7pm or '+old+'.'))

    def test_place_cannot_substitute_for_subject(self):
        b=reconstruct('Draft a one-sentence notice for a rock concert in Vienna on Saturday.',[])
        self.assertTrue(b.check('The concert in Vienna is on Saturday.'))
        self.assertFalse(b.check('Vienna hosts a rock concert on Saturday.'))

    def test_check_implicit_clock(self):
        b=reconstruct('Write a notice about the classical concert at midnight.',[])
        self.assertTrue(b.check('Enjoy an afternoon of music at the classical concert at midnight.'))
        self.assertFalse(b.check('Enjoy music at the classical concert at midnight.'))
        b=reconstruct('Write a notice about our Sunday brunch at 10am.',[])
        self.assertFalse(b.check('Our Sunday brunch starts at 10am.'))

    def test_pure_edit_versus_combined_edit(self):
        h=[dict(user='Write a one-sentence invitation to the art fair on Friday at noon.',
                assistant='See you at the art fair on Friday at noon.')]
        draft=Mock(side_effect=AssertionError)
        b=reconstruct('Switch the date to Sunday and retain everything else.',h)
        self.assertEqual(b.generate(draft,Mock()),'See you at the art fair on Sunday at noon.')
        b=reconstruct('Switch the date to Sunday and make it more formal.',h)
        draft=Mock(return_value='You are invited to the art fair on Sunday at noon.')
        self.assertEqual(b.generate(draft,Mock()),draft.return_value)
        draft.assert_called_once()

    def test_slot_grammar_shared_with_history(self):
        h=[dict(user='Write a one-sentence invitation to an art sale on Friday at noon.',
                assistant='Join us at the art sale on Friday at noon.')]
        for verb in ['Shift','Move','Reschedule','Adjust','Update','Change','Switch']:
            q=verb+' the day to Sunday and preserve the time.'
            checked=reconstruct(q,h)
            candidate=checked.generate(Mock(side_effect=AssertionError),Mock())
            prior=h+[dict(user=q,assistant=candidate)]
            latest=reconstruct('Change the time to 7pm.',prior)
            self.assertEqual(latest.generate(Mock(side_effect=AssertionError),Mock()),
                             'Join us at the art sale on Sunday at 7pm.')

class CopySafety(unittest.TestCase):
    def test_extra_date(self):
        b=reconstruct('Write a notice for the boat race on Friday.',[])
        self.assertTrue(b.check('Watch the boat race today, Friday.'))
        self.assertFalse(b.check('Watch the boat race on Friday.'))

    def test_double_word(self):
        b=reconstruct('Write a notice for a boat race on Friday.',[])
        self.assertTrue(b.check('The boat boat race is on Friday.'))

    def test_short_location(self):
        b=reconstruct('Write an invitation to a concert in Bath on Tuesday.',[])
        self.assertTrue(b.check('Bath concert in Bath on Tuesday!'))
        self.assertTrue(b.check('Join the concert in Bath at our theater on Tuesday!'))
        self.assertFalse(b.check('Join us in Bath at the concert on Tuesday!'))

    def test_compact_place_for_longer_candidate(self):
        b=reconstruct('Write an eleven-word invitation to a dance in Cork on Sunday at noon.',[])
        text=b.assemble(b.event_line(),'Bring a friend and dance with us!')
        self.assertIsNotNone(text)
        self.assertFalse(b.check(text))

class DraftStreamTest(unittest.TestCase):
    def test_only_single_draft_streams(self):
        spans=[]
        def produce(system,task,*args,**opts):
            spans.append(opts.get('preview_span'))
            return ''
        produce.streams_prose=True
        brief=reconstruct('Write a two-sentence invitation to our gallery opening on Thursday at noon.',[])
        brief.generate(produce,lambda _:None)
        self.assertEqual(spans,[('','',''),('','',''),None])
