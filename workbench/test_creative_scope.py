from unittest import TestCase
from longform import creative_scope,extended_work,target

class Scope(TestCase):
    def test_scope(self):
        for q in ["I need a keynote about open space","Give me a 700-word essay on transit","Let's build a long-form newsletter about tools","A 4-minute speech for graduation","Compose a 3-page monologue","Prepare a podcast script about farming"]:
            self.assertTrue(creative_scope(q),q)
        for q in ['Write a short email about a speech','Build a song lyrics app','Can you review my 700-word essay?', 'Summarize a 5-minute keynote','Send a newsletter','Write a Python script to format lyrics','Who gave the keynote?','Change the opening of my 500-word speech']:
            self.assertFalse(creative_scope(q),q)
        self.assertEqual(target("Let's build a chapter about a bird"),750)
        self.assertEqual(target('I need a 600-word story about a diver'),600)

    def test_units(self):
        s=creative_scope('Give me three verses and a bridge about home')
        self.assertEqual(s[2],['verse']*3+['bridge'])
        s=creative_scope('Compose a song with a verse, chorus, verse and chorus about travel')
        answers=iter(['plan','Over the dunes','Under the moon','Into the rain'])
        value,ok=extended_work('Compose a song',s,lambda *args:next(answers),lambda _:None)
        self.assertTrue(ok)
        self.assertEqual(value.count('Under the moon'),2)

    def test_variants(self):
        for lead in ('Give me','I need','Could you craft','Prepare','Let’s develop',''):
            for form in ('essay','blog post','newsletter','keynote','lecture','monologue','speech','screenplay'):
                with self.subTest(lead=lead,form=form):
                    self.assertEqual(creative_scope(f'{lead} a 540-word {form} about train travel'), (form,540,[]))
                    self.assertFalse(creative_scope(f'{lead} a 540-word {form} parser'))
        self.assertEqual(creative_scope('Give me three verses and a bridge about a bridge, four lines each')[1:],(16,['verse']*3+['bridge']))
        self.assertEqual(creative_scope('A song about fog with three verses, 6 lines each')[1:],(18,['verse']*3))

    def test_completed_transfer(self):
        import re
        from longform import narrated_deadline
        request='A missing parcel. Return the parcel to its owner by sunset.'
        deadline=re.search('by sunset',request)
        for line,ok in [('By sunset, she handed the parcel to its owner.',True),
                        ('By sunset, she hoped to give the parcel to its owner.',False),
                        ('By sunset, she handed the parcel to a stranger.',False)]:
            self.assertEqual(narrated_deadline(line,deadline,request),ok)
