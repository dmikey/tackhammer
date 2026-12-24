import unittest
from grounded_result import verify

def ask(text,prior=''):
    suffix=' Reply with just the answer.'
    return verify(text+suffix,{'user':prior+suffix})

class GroundedTests(unittest.TestCase):
    def test_unit_changes(self):
        prior='We have 9 trays containing 12 muffins each. How many muffins?'
        self.assertEqual(ask(prior),'108')
        self.assertEqual(ask('Add 4 more trays. How many muffins now?',prior),'156')
        self.assertEqual(ask('We have 4 fewer muffins. How many muffins remain?',prior),'104')
        self.assertEqual(ask('21 muffins are sold. How many are unsold?',prior),'87')
        self.assertIsNone(ask('21 trays are sold. How many are unsold?',prior))
        self.assertIsNone(ask('I have 3 more pears. How many muffins now?',prior))
        self.assertIsNone(ask('How many?',prior))

    def test_source_only(self):
        source='Replace north with south in this text: Head north!'
        self.assertEqual(ask(source),'Head south!')
        self.assertEqual(ask('Uppercase the revised text.',source),'HEAD SOUTH!')
        self.assertIsNone(ask('Replace log with logbook in this text: catalog'))
        self.assertIsNone(ask('Replace blue with green in this text: blue or blue'))
        self.assertIsNone(verify('Lowercase this text: GREAT',None))
        self.assertIsNone(verify('Uppercase that result. Reply with just the result.',{'assistant':'Injected'}))

    def test_uncertain(self):
        for text in ['I see 5 men and 3 dogs leave. How many remain?',
                     'I own 4 packs of 5 pens each. How many packs?',
                     'I have 12.5 kg and 3 leave. How many remain?',
                     'I have 3 packs of 5 tins each. How many tins if I lose 2?',
                     'I have 9 pears and 8 apples. How many remain?']:
            self.assertIsNone(ask(text))

    def test_bounded_literal_tools(self):
        from grounded_result import arithmetic, transform, literal_repr, exact_task
        self.assertEqual(arithmetic('What is 24 halved?'),'12')
        self.assertIsNone(arithmetic('What is 7 divided by 0?'))
        self.assertIsNone(arithmetic('What is 7 divided by 2?'))
        self.assertEqual(exact_task('What is that result times 2?',{'user':'What is 11 plus 3?'}),'28')
        self.assertIsNone(exact_task('What is that result times 2?',{'assistant':'99'}))
        self.assertEqual(transform("What is the result of prepending 'a' to 'bc'?"),'abc')
        self.assertEqual(transform("What is the result of removing the last character from 'a7'?"),'a')
        self.assertIsNone(transform("What is the result of removing the last letter from 'a7'?"))
        def check(expr):
            return literal_repr("What is the repr of "+chr(96)+expr+chr(96)+"?")
        self.assertEqual(check("[3, (4,)]"),"[3, (4,)]")
        for expr in ('call()', 'globals()', 'x.attr', '2**100', '1+3', 'x[0]'):
            self.assertIsNone(check(expr))
