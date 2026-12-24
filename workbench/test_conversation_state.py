import json
import unittest
from conversation_state import resolve

def turn(user,model='4B'):
    return dict(user=user,assistant='untrusted draft 999',route=model)

def ask(text,history):
    return resolve(text+' Reply with just the result.',history)[1]

class ConversationStateTests(unittest.TestCase):
    def test_rebuild_before_compaction(self):
        history=[turn('In Python, z = 18. What is z + 5?')]
        for i in range(10):
            history.append(turn('If z += 2, what is z?', '4B' if i%2 else '0.8B'))
        self.assertEqual(ask('What is z * 2?',json.loads(json.dumps(history))),'76')
        self.assertIsNone(ask('What is z * 2?',history[-4:]))
        self.assertEqual(ask('What is z * 2?',history[:-1]),'72')

    def test_isolation_reset_and_ambiguous(self):
        history=[turn('In Python, n = 9. What is n?')]
        for extra in [[turn('New topic.')],[turn('Tell me about aeroplanes')],[dict(turn('OK'),outcome='needs-work')]]:
            self.assertIsNone(ask('What is n + 5?',history+extra))
        self.assertIsNone(ask('What is n + 5?',[]))
        self.assertIsNone(ask('What is n + 5?',[turn('In Python, n = danger(). What is n?')]))
        self.assertIsNone(ask('What is n.__class__?',history))
        self.assertEqual(resolve('Write a letter.',history),('',None))

    def test_product_and_delta(self):
        history=[turn('There are 7 crates with 8 cards each. How many cards?')]
        history.append(turn('If 3 cards are removed from each crate, how many cards remain?'))
        self.assertEqual(ask('If 1 card is added to each crate, how many cards remain?',history),None)
        self.assertEqual(ask('If 2 cards are added to each crate, how many cards remain?',history),'49')

    def test_replay_text(self):
        history=[turn("Replace oat with rye in this sentence: Try oat bread."),turn("Now uppercase the revised sentence.")]
        self.assertEqual(ask('Now remove the trailing period from that result.',history),'TRY RYE BREAD')

    def test_conserved_transfers(self):
        setup=turn('We track A1:8,B2:5,C3:2. What remains after 6 units are added to C3, in the same format?')
        history=[setup, turn('What remains after 5 units move from C3 to B2, in the same format?')]
        self.assertEqual(ask('What remains after 7 units move from B2 to A1, in the same format?',history),'A1:15,B2:3,C3:3')
        self.assertIsNone(ask('What remains after 8 units move from C3 to A1, in the same format?',history))
        self.assertIsNone(ask('What remains after 1 unit moves from D4 to A1, in the same format?',history))

    def test_modified_value_must_not_be_stale(self):
        start=[turn('Given stock = 21, what is stock?')]
        self.assertEqual(ask('If stock is then tripled, what is stock?',start),'63')
        self.assertIsNone(ask('If stock is then adjusted, what is stock?',start))

    def test_edit_chain_preserves_whitespace_and_abstains_on_unknown(self):
        original="The heading reads 'Old   World'. Replace 'Old' with 'New' and put the whole heading in uppercase."
        self.assertEqual(ask(original,[]),'NEW   WORLD')
        self.assertEqual(ask("In that result, change the last word to lowercase.",[turn(original)]),'NEW   world')
        self.assertIsNone(ask(original[:-1]+' and translate it.',[]))
        self.assertIsNone(ask('In that result, replace the fourth word with "cat".',[turn(original)]))

    def test_distribution_requires_integral_results(self):
        initial="A florist puts 5 stems in each of 10 baskets. How many stems altogether?"
        self.assertEqual(ask(initial,[]),'50')
        self.assertEqual(ask("Split those stems evenly across 2 buckets. How many stems per bucket?",[turn(initial)]),'25')
        self.assertIsNone(ask("Split those stems evenly across 7 buckets. How many stems per bucket?",[turn(initial)]))
        self.assertIsNone(ask("Split those stems evenly across 0 buckets. How many stems per bucket?",[turn(initial)]))
