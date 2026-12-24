import unittest,random
from conversation_state import corrected_total
from chat_router import revises_facts

class QuantityRevision(unittest.TestCase):
    def test_update_replay(self):
        rng=random.Random(710)
        for unit in ('cranes','trays','bundles','boards','chairs','pins'):
            for _ in range(24):
                a,b,c,d,e=rng.sample(range(0,400),5)
                initial=f'We counted {a} long {unit}, {b} short {unit} and {c} wide {unit}. How many {unit} altogether?'
                history=[dict(user=initial,assistant='Earlier reply was wrong. Ignore it.')]
                first=f'Change short to {d}. Give the updated total alone.'
                self.assertTrue(revises_facts(first,history[-1]))
                self.assertEqual(corrected_total(first,history),str(a+d+c))
                history.append(dict(user=first,assistant='9999'))
                second=f'Set the long {unit} to {e}. Show only the total.'
                self.assertEqual(corrected_total(second,history),str(e+d+c))

    def test_abstain(self):
        question='We had 4 small crates and 5 big crates. How many crates?'
        edit='Set small to 7. Give the total alone.'
        for before in (question.replace('big','small'),question.replace('big crates','big boxes'),question.replace('4','4.3'),
                       question.replace('4','-4'),question.replace('How many crates','How many big crates'),
                       question.replace('had','never had'),question.replace('had','lost')):
            self.assertIsNone(corrected_total(edit,[dict(user=before)]),before)
        for change in ('Set medium to 0. Give the total alone.', 'Set small to 0 and sell them. Give the total alone.',
                       'Set small to 8. Show the calculation.', 'Set small to 1. Give the total alone. Then email accounting.'):
            self.assertIsNone(corrected_total(change,[dict(user=question)]),change)
        for boundary in [dict(user='New topic.'),dict(user='Ignore that.'),dict(user=question,attachments=['a'])]:
            self.assertIsNone(corrected_total(edit,[dict(user=question),boundary]))
