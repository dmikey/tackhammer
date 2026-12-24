import unittest
from expression_repair import suggest,valid

class ExpressionRepair(unittest.TestCase):
    def test_counterexample(self):
        calls=[]
        def infer(mode,prompt):
            calls.append(mode)
            return ('input[0]' if mode=='independent' else 'max(scores)'),mode
        reply=suggest('Repair this Python expression: `min(scores)`. Choose the largest.\nFailure: [1, 8] expected 8, got 1',infer)
        self.assertEqual(reply['answer'],'`max(scores)`')
        self.assertEqual(calls,['independent','evidence'])

    def test_unsupported(self):
        for text in ('Fix the repository','Fix this Python expression: `os.system(x)`. Run it.',
                     'Review the Python expression `sum(xs)`. Explain it.',
                     'Check this Python expression `a+b`. Total.'):
            self.assertIsNone(suggest(text,self.fail))

    def test_preserve(self):
        for reply in ('other[0]', 'exec(input)', 'input.clear()', 'input.__class__'):
            self.assertIsNone(suggest('Fix this Python expression `sum(xs)` to count elements.',lambda *a:(reply,'test')))

    def test_multiple_observations(self):
        self.assertFalse(valid('min(x)','x[0]',{'x'},'Failure: [9, 1] expected 9, got 1\nRejected: min(x)\nFailure: [1, 9] expected 9, got 1'))

    def test_recheck_chat_fallback(self):
        from expression_repair import finish_suggestion
        q='Could you please fix this Python expression: `max(prices)`. Select the cheapest.\nFailure: [7, 2] expected 2, got 7'
        def answer(s):
            return finish_suggestion(q,dict(answer=s,route='local'))
        self.assertEqual(answer('Misleading intro\n```python\nresult = min(prices)\n```')['answer'],'`min(prices)`')
        for value in ['max(prices)','min(other)','min(prices); print(prices)','eval(prices)','```py\nmin(prices)\n```\n```py\nmax(prices)\n```']:
            self.assertEqual(answer(value)['response_state'],'failed')
        self.assertEqual(finish_suggestion(q,dict(route='Redirected')),dict(route='Redirected'))

    def test_preservation_is_behavioral(self):
        from expression_repair import finish_suggestion
        text='Fix this Python expression `label.upper()` to trim whitespace and retain original casing.'
        for proposal in ('label.upper()','label.strip().lower()'):
            self.assertEqual(finish_suggestion(text,dict(answer=proposal))['response_state'],'failed')
        self.assertEqual(finish_suggestion(text,dict(answer='label.strip()'))['answer'],'`label.strip()`')
