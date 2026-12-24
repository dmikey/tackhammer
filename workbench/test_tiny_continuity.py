import unittest
from tiny_policy_recall import recall
from tiny_policy_verify import reconstruct

class TurnTests(unittest.TestCase):
    def test_source(self):
        for field,a,b in [('amount','$63','$37'),('year','1891','1906'),('time','9pm','6pm'),('day','Sunday','Wednesday')]:
            h=[dict(user='We chose '+a,assistant='I suggest '+b),
               dict(user=f'Which {field} did you suggest?',assistant=b)]
            self.assertEqual(recall(f'What {field} did I pick?',h).value,a)
            self.assertEqual(recall(f'Which {field} did you say?',h).value,b)
            for x in [dict(user='Another topic'),dict(user='Was it '+a+'?'),dict(h[-1],attachments=['x'])]:
                self.assertIsNone(recall(f'What {field} did I mention?',h+[x]).value)
    def test_edit_after_question(self):
        h=[dict(user='Write a one-sentence invitation for a recital on Tuesday at noon.',
                assistant='Join us for a recital on Tuesday at noon.'),
           dict(user='Change the time to 3pm.',assistant='Join us for a recital on Tuesday at 3pm.')]
        for q in ['When is it?', 'Which time did you use?', 'How many words are in it?']:
            b=reconstruct('Move it to Saturday.',h+[dict(user=q,assistant='Invented venue at 7pm.')])
            self.assertEqual(b.required,dict(time='3pm',day='Saturday'))
            self.assertEqual(b.old[-1],h[-1]['assistant'])
            self.assertEqual(b.generate(lambda *args: self.fail(),lambda _:None),'Join us for a recital on Saturday at 3pm.')
        for q in ['What time is the train?', 'Did we pick a room?', 'Forget that.', 'What is the date in Rome?']:
            self.assertIsNone(reconstruct('Change the day to Monday.',h+[dict(user=q)]))
    def test_failed_turn_is_not_a_draft(self):
        h=[dict(user='Write a one-sentence notice for a concert on Friday.',assistant='Unverified price $35.',outcome='needs-work')]
        b=reconstruct('Move it to Tuesday.',h)
        self.assertEqual(b.old,[''])
        self.assertEqual(b.required['day'],'Tuesday')

from tiny_policy_recall import project_answer
class RelationshipTests(unittest.TestCase):
    def history(self,*texts):
        return [dict(user=t,assistant='Ari owns River.') for t in texts]
    def test_derive(self):
        for a,b in [('Mira','Mira'),('Cato','Mira'),('Mira','Cato')]:
            h=self.history(f'{a} owns Pine.',f'{b} owns River.')
            self.assertTrue(project_answer('Do Pine and River share the same owner?',h).startswith('Yes.' if a==b else 'No.'))
            h+=self.history('Pine depends on River.')
            self.assertEqual(project_answer('Who owns Pine’s dependency?',h),f'{b} owns River.')
            h+=self.history('Actually, the owner of River is Lee.')
            self.assertEqual(project_answer('Who owns Pine’s dependency?',h),'Lee owns River.')
            self.assertEqual(project_answer('Who owns Pine?',h),f'{a} owns Pine.')
    def test_references(self):
        h=self.history('The goal of River is faster builds.', 'River’s deadline is Tuesday.', 'The deadline for Pine is Friday.', 'What is the goal of River?')
        self.assertEqual(project_answer('What’s its deadline?',h),'River’s deadline is Tuesday.')
        self.assertEqual(project_answer('What is its goal?',h),'River’s goal is faster builds.')
        for x in ['Forget that.', 'A new issue', 'Do Pine and River share the same goal?', 'Who owns Dawn?']:
            self.assertIsNone(project_answer('What is its goal?',h+self.history(x)))
    def test_no_evidence(self):
        h=self.history('Lee owns River.')
        for row in [dict(user='River’s owner is unknown.'),dict(user='Who owns River?',pending_tool=True),
                    dict(user='Lee no longer owns River.'),dict(user='Ari owns River.',origin_chat=True)]:
            self.assertIsNone(project_answer('Who owns River?',h+[row]))
        self.assertIsNone(project_answer('Who owns River?',self.history('Who owns River?')))
        self.assertIsNone(project_answer('Who owns River? Send it.',h))

class VoiceTests(unittest.TestCase):
    def test_voice_change(self):
        for event in ['the quilt fair in Perth on Tuesday','the book club in Dijon on Monday']:
            first='Welcome to '+event+'.'
            h=[dict(user='Write a one-sentence welcome to '+event+'.',assistant=first)]
            b=reconstruct('Make it personal.',h)
            personal='I’d love to see you at '+event+'.'
            formal='You are cordially invited to '+event+'.'
            for old in [first,first.replace('the ', 'our '),formal]:
                self.assertTrue(b.check(old))
            self.assertFalse(b.check(personal))
            h.append(dict(user='Make it personal.',assistant=personal))
            b=reconstruct('Use a more formal tone.',h)
            self.assertTrue(b.check('We hope you can join us for '+event+'.'))
            self.assertFalse(b.check(formal))
            self.assertTrue(b.check(formal.replace('invited','invited for dinner')))

    def test_swapped_roles(self):
        b=reconstruct('Write a one-sentence welcome to a concert in Verona on Tuesday.',[])
        self.assertFalse(b.check('Welcome to a concert on Tuesday in Verona.'))
        for wrong in ['Welcome to a concert in Tuesday, Verona.', 'Welcome to a concert on Verona in Tuesday.']:
            self.assertTrue(b.check(wrong))

class DeclarationTests(unittest.TestCase):
    def test_unknown_background(self):
        for x,y in [('Kite','Willow'),('Neri','Olive'),('Ivy','Delta')]:
            self.assertIn(x,project_answer(f'{x} owns {y}.',None))
            self.assertIn(y,project_answer(f'{x} depends on {y}.',[]))
            self.assertIsNone(project_answer(f'Who owns {y}',[]))
            self.assertIsNone(project_answer(f'{x} owns {y}?',[]))
            self.assertIsNone(project_answer(f'{x} owns {y}. Publish that.',[]))

class ChangedRelationshipTests(unittest.TestCase):
    def test_update_and_unknown(self):
        h=[dict(user='Lio owns Cedar.'),dict(user='Spruce depends on Cedar.')]
        self.assertIn('haven’t specified',project_answer('Who owns Spruce?',h))
        self.assertIn('instead of Lio',project_answer('Correction: Ada owns Cedar.',h))
        h.append(dict(user='Correction: Ada owns Cedar.'))
        self.assertEqual(project_answer('Who owns Spruce’s dependency?',h),'Ada owns Cedar.')
        self.assertNotIn('Lio',project_answer('Who owns Cedar?',h))
        self.assertIsNone(project_answer('Who owns Spruce?',h+[dict(user='Switch topics.')]))

class RegisterTests(unittest.TestCase):
    def test_intent(self):
        from tiny_policy_verify import style_request
        for frame in ['Make it sound more {}.', 'Could you make it feel a little more {}?', 'Give it a {} tone.', 'Use a more {} voice.', 'Make this read slightly more {}.']:
            for word,want in [('inviting','warm'),('friendly','friendly'),('formal','formal'),('conversational','casual'),('cheerful','lively')]:
                self.assertEqual(style_request(frame.format(word)),want)
        for q in ['Make it less formal.', 'Give it a deadline.', 'Make it feel warm and send it.', 'Make it shorter.', 'Make it not playful.']:
            self.assertIsNone(style_request(q))

    def test_schedule_and_tone(self):
        from unittest.mock import Mock
        from tiny_policy_verify import WORD
        for length in range(11,16):
            h=[dict(user=f'Draft a {length}-word invitation for a sunrise walk in Darwin on Thursday at 6am.',assistant='Unverified draft',outcome='needs-work'),
               dict(user='Move it to Sunday.',assistant='Unverified change',outcome='needs-work')]
            b=reconstruct('Make it feel a little more inviting.',h)
            result=b.generate(Mock(side_effect=AssertionError),Mock())
            self.assertEqual(len(WORD.findall(result)),length)
            self.assertTrue(all(x in result for x in ('Sunday','Darwin','6am')))
            self.assertNotIn('Thursday',result)

class ScheduleTests(unittest.TestCase):
    def test_read_after_edit(self):
        from tiny_policy_recall import logistics
        h=[dict(user='Draft an announcement for a workshop on Monday at 2pm.',assistant='It starts at 9am.'),
           dict(user='Move it to Tuesday.'),dict(user='Change the time to 7pm.')]
        for q in ['When does it begin?', 'When is that?', 'When will the event take place?']:
            self.assertEqual(logistics(q,h),'Tuesday at 7pm.')
        self.assertEqual(logistics('What time does it start?',h),'7pm')
        self.assertEqual(logistics('What day is it?',h),'Tuesday')
        for q in ['What time is it in Rome?', 'When does the show end?', 'When did the war start?']:
            self.assertIsNone(logistics(q,h))
        for x in ['Disregard that.', 'What about our room?', 'Draft an invitation for noon or 1pm.', 'Write a notice for a tour ending before 5pm.']:
            self.assertIsNone(logistics('When does it start?',h+[dict(user=x)]))
