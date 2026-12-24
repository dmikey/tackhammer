import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from model_slot import ModelSlot
import studio_agent as agent

class CodingHorizon(unittest.TestCase):
    def generate(self, prompt, output, *, checkpoint=None, planning=False, localized=False):
        class Tokenizer:
            def decode(self, ids):
                return ''.join(map(chr,ids))
        def generate(model, tok, messages, mode, limit, **kw):
            prior=kw['prompt_ids'][1:]
            self.assertEqual(prior,list(map(ord,output[:len(prior)])))
            ids=[]
            for char in output[len(prior):len(prior)+limit]:
                ids.append(ord(char))
                if kw['emit'](ids) is False:break
            return dict(ids=ids)
        engine=SimpleNamespace(coding_path=lambda _:True, resident=lambda *a,**kw:(None,Tokenizer()), decoded=str)
        run=SimpleNamespace(encode=lambda *a:[7],generate=generate)
        with patch.dict(sys.modules,engine=engine,run=run),patch.object(ModelSlot,'foreground_waiting',return_value=False):
            return agent.infer(prompt,planning,localized,checkpoint=checkpoint)

    def test_long_implementation(self):
        for goal,lang in [('Migrate the database','sql'),('Refactor pagination','rust'),('Fix UI tests','swift'),('Split endpoints','ts'),('Continue','py')]:
            with self.subTest(goal=goal):
                reply='Preserve interfaces.\n```'+lang+'\n'+'\n'.join('value_'+str(i)+' = '+str(i) for i in range(200))+'\n```'
                self.assertEqual(len(self.generate(goal,reply)),len(reply))
                self.assertEqual(self.generate(goal,reply,checkpoint=list(map(ord,reply[:1800]))),reply)

    def test_formats(self):
        self.assertLessEqual(len(self.generate('repair','x'*4000)),1610)
        self.assertLessEqual(len(self.generate('fix','x'*4000,localized=True)),420)
        plan=json.dumps([dict(scope=f'src/{i}.js',after=i-1) for i in range(48)])
        self.assertEqual(self.generate('coordinate',plan,planning=True),plan)

    def test_large_selection(self):
        code=''.join(f'const k{i}={i};\n' for i in range(590))
        self.assertGreater(len(code),8192)
        reply='Plan.\n```js\n'+code+'```'
        self.assertEqual(agent.parse(reply,'x\n')[1],code)
        self.assertIsNone(agent.parse(reply[:-3],'x\n'))
        self.assertIsNone(agent.parse(reply[:-3]+'api_key=fake_example\n```','x\n'))

    def test_long_checkpoint_handoff(self):
        with tempfile.TemporaryDirectory() as d,patch('model_slot.ModelSlot',lambda:ModelSlot(d)),patch.object(agent,'_generate_slice',side_effect=[({'resume':[1]*2100},1),('done',2)]):
            self.assertEqual(agent.propose(Path(d),'restructure'), 'done')

class LongFileContext(unittest.TestCase):
    def test_definitions_and_callers_in_large_modules(self):
        for declaration in ['export function normalize(v: string) {', 'func normalize(v string) string {',
                            'def normalize(v):', 'pub fn normalize(v: i32) -> i32 {',
                            'private func normalize(_ v: Int) -> Int {']:
            prefix=declaration+'\n'+'// unrelated context\n'*750
            section='def parse_value(data):\n    return normalize(data)'
            suffix='\n'*3+'log(parse_value(payload))\nconst secret="example"'
            context=agent.section_context(prefix,section,suffix)
            self.assertIn(declaration,context)
            self.assertIn('log(parse_value(payload))',context)
            self.assertNotIn('unrelated',context)
            self.assertNotIn('example',context)
            self.assertLessEqual(len(context),720)

    def test_oversized_and_unrelated(self):
        self.assertFalse(agent.section_context('def old(): pass\n','return older()', ''))
        self.assertFalse(agent.section_context('def load(): token=example\n','return load()', ''))
        context=agent.section_context('const border = 4;\n'*100,'return border','')
        self.assertEqual(context.count('const border'),1)

    def test_requested_dependency_not_yet_called(self):
        prefix='def seconds_per_day():\n    return 86400\n\ndef seconds_per_week():\n    return 604800\n'
        selected='def convert(seconds):\n    return seconds'
        ctx=agent.section_context(prefix,selected,'',goal='Convert seconds to days with the existing helper')
        self.assertIn('seconds_per_day',ctx)
        self.assertNotIn('seconds_per_week',ctx)

class Reuse(unittest.TestCase):
    def test_explicit_dependency(self):
        goal='Use the existing helper to calculate the total'
        context='def base_amount():\nlog(current(x))'
        key=agent.required_helper(goal,context)
        self.assertEqual(key,'base_amount')
        self.assertEqual(agent.required_helper('Normalize dates using the existing calendar helper',context),key)
        self.assertFalse(agent.calls_helper('return 3 # base_amount()',key,'main.py'))
        self.assertTrue(agent.calls_helper('return x + base_amount()',key,'main.py'))
        self.assertIsNone(agent.required_helper('Do not use the existing helper',context))
        self.assertIsNone(agent.required_helper('Summarize',context))
        self.assertIsNone(agent.required_helper(goal,context+'\ndef other_helper():'))
