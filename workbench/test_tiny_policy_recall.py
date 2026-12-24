import unittest
from tiny_policy_recall import recall

class RecallTests(unittest.TestCase):
    def test_speaker_and_value_swap(self):
        pairs={'year':('1918','1957'),'day':('Friday','Sunday'),'time':('8am','noon'),'amount':('$10.00','€30')}
        for k,(a,b) in pairs.items():
            for x,y in ((a,b),(b,a)):
                row=dict(user='I chose '+x,assistant='My suggestion was '+y+'.')
                for who,want in [('I',x),('you',y)]:
                    self.assertEqual(recall(f'Which {k} did {who} suggest earlier?',[row]).value,want)
    def test_no_unsupported_selection(self):
        q='What year did you list?'
        for text in ['1980 or 1981','https://example.org/2010','Not 2000','Possibly 2011','a $2023 grant','code 2020','nothing']:
            self.assertIsNone(recall(q,[dict(assistant='2001'),dict(assistant=text)]).value)
        self.assertIsNone(recall(q,[dict(assistant='1930',pending_tool=True)]).value)
    def test_facts_and_actions_out_of_scope(self):
        for q in ['What year is it?', 'What time did you say? Send it.', 'Which day did I pick for my trip?']:
            self.assertIsNone(recall(q,[dict(user='Friday')]))

class LogisticsTests(unittest.TestCase):
    def test_scoped(self):
        from tiny_policy_recall import logistics
        event='Write a notice for a concert on Monday.'
        h=[dict(user=event,assistant='Free entry.'),dict(user='Can children attend?')]
        for q in ['Is there a fee?', 'Are supplies included?', 'Do we need to register?', 'Is it accessible?']:
            self.assertIn('specify',logistics(q,h))
        for q in ['What is the cost of running a server?', 'Is Python free?', 'Should I bring snacks?', 'How much does a car cost?']:
            self.assertIsNone(logistics(q,h))
        self.assertIsNone(logistics('Is it free?',[dict(user=event+' Admission costs $3.')]))
