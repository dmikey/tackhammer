import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import longform as prose
import craft
import cpu_profile
import outline
from turn_policy import small_generation


class Depth(unittest.TestCase):
    def test_natural_stop(self):
        for query in ['Hey','How does it work? One line only.', 'Give me a title','Explain in 2 sentences','Why is this? Just the answer.']:
            self.assertFalse(prose.next_step(query,'A reply.'))
        self.assertFalse(prose.next_step('Explain tides','Here is how it works. For example, a spring tide has a larger range.'))
        self.assertTrue(prose.next_step('Explain tides','The moon pulls on Earth.'))
        self.assertFalse(prose.next_step('Explain tides','Which coast?'))
        self.assertFalse(prose.next_step('Explain tides','TOOL_QUERY lookup'))
        self.assertTrue(prose.next_step('Tell me more','The difference comes from',exhausted=True))

    def test_scope(self):
        for query in ['Write a user story', 'Write chapter notes','Plan a six chapter mystery',
                      'Tell me a short story','Write a chapter and save the file','Write a 50 word story',
                      'Write an email about a story','Tell me a true story']:
            self.assertEqual(prose.target(query),0,query)
        self.assertEqual(prose.target('Draft a chapter about lost luggage'),750)
        self.assertEqual(prose.target('Can you tell me a story?'),360)
        self.assertEqual(prose.target('Write a 4-page chapter'),1000)
        self.assertIn('placeholders',prose.guidance('Write a CV for a designer'))
        self.assertIn('objection',prose.guidance('Draft a marketing email'))
        self.assertIn('team message',prose.guidance('Write a Slack message'))
        self.assertIn('quotes',prose.guidance('Write a news article'))

    def test_copy_detection(self):
        body = 'The tree bent until the children could reach its lowest branch.'
        self.assertTrue(outline.repeated('New name — '+body+' Then a storm arrived.', ['First — '+body]))
        self.assertFalse(outline.repeated('Arrival — Lila came home with nothing but an empty jar.',[body]))
        self.assertEqual(prose.passage(body+' '+body+' And more',[ ],4),body)
        self.assertFalse(prose.passage('TOOL_QUERY send',[],1))

    def test_rolling_context(self):
        thread=[dict(user='Plan a 12 chapter story',assistant='1. Gate\n6. Bridge\n7. Cellar\n12. Home')]
        thread += [dict(user='Develop chapter five',assistant='Chapter 5')] * 9
        query='Expand chapter seven'
        ref=outline.reference(thread,query)
        prompt=outline.focus(*ref,query,thread)
        self.assertIn('Cellar',prompt)
        self.assertNotIn('12. Home',prompt)
        self.assertIn('chapter 13',outline.focus(*ref,'Add a final chapter',thread))
        self.assertIsNone(outline.reference(thread,'Plan a different 6 chapter story'))

    def test_failure_is_bounded(self):
        calls=[]
        def generate(*args):
            calls.append(1)
            return 'Not a complete sentence'
        result, ok=prose.compose('Story',750,generate,lambda v:None)
        self.assertEqual((result,ok,len(calls)),('',False,4))

    def test_repair_only_current_block(self):
        def paragraph(tag):
            return ' '.join(f'{tag}{n}.' if n%20==19 else f'{tag}{n}' for n in range(100))
        stream=iter(['1. Trip\n2. Choice\n3. Return',paragraph('abc'),paragraph('abc'),paragraph('def'),paragraph('ghi')])
        snapshots=[]
        result,complete=prose.compose('Adventure',300,lambda *_:next(stream),snapshots.append)
        self.assertTrue(complete)
        self.assertEqual(len(result.split()),300)
        self.assertEqual(len(snapshots),3)
        self.assertTrue(all(result.startswith(snapshot) for snapshot in snapshots))

    def test_machine_and_pressure(self):
        from types import SimpleNamespace
        with patch('turn_policy.compact_host',return_value=True),patch('recording_policy.budget',return_value=SimpleNamespace(model='4B')):
            self.assertTrue(small_generation(dict(mode='Automatic')))
            self.assertFalse(small_generation(dict(mode='4B local')))
        with patch('recording_policy.budget',return_value=SimpleNamespace(model='defer')):
            with self.assertRaises(ValueError):small_generation(dict(mode='Automatic'))

    def test_design_bank(self):
        data=json.loads(Path(craft.__file__).with_name('composition.json').read_text())
        self.assertGreaterEqual(len(set(d['composition'] for d in data)),100)
        self.assertFalse(craft.direction('hello'))

    def test_js_neighbors(self):
        with TemporaryDirectory() as d:
            root=Path(d).resolve()
            source="import { fetchProfile } from './api';\nexport function useProfile(){}"
            (root/'api.ts').write_text('export function fetchProfile(){}')
            (root/'queries.ts').write_text(source)
            (root/'Profile.tsx').write_text("import {useProfile} from './queries'")
            (root/'unrelated.ts').write_text('const queries = 4')
            self.assertEqual([i['path'] for i in craft.related(root,'queries.ts',source)],['api.ts','Profile.tsx'])
            self.assertEqual(craft.edges('queries.ts',source,{'api.js','api.ts'}),[])
            self.assertEqual(craft.edges('src/a.ts',"require('../../escape')",{'../escape.js'}),[])

    def test_cpu_profile(self):
        with TemporaryDirectory() as d:
            root=Path(d).resolve()
            js=root/'app.js'
            js.write_text('function main(){}')
            profile=root/'run.cpuprofile'
            data=dict(nodes=[dict(id=1,callFrame=dict(functionName='main',lineNumber=0,url=js.as_uri()))],samples=[1,1],timeDeltas=[16,20])
            profile.write_text(json.dumps(data))
            self.assertIn('main at app.js#1',cpu_profile.inspect(root,profile.name)['answer'])
            self.assertIsNone(cpu_profile.requested('Upload run.cpuprofile'))
            self.assertEqual(cpu_profile.requested('Inspect run.cpuprofile'),'run.cpuprofile')
            profile.write_text('{}')
            with self.assertRaises(ValueError):cpu_profile.inspect(root,profile.name)
            with self.assertRaises(ValueError):cpu_profile.inspect(root,'../run.cpuprofile')
