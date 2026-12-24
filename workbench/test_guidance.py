import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import engineering_skills as skills
import next_stack,telemetry,html_scenario

class Guidance(unittest.TestCase):
    def test_context(self):
        for prompt in ('Go for it','go for it','hey'):
            self.assertEqual(skills.select(prompt),[])
        for path,source,target in [('lib.rs','','Rust'),('main.go','','Go'),('jobs.py','','Python'),
            ('urls.py','from django.urls import path','Django'),('api.py','from flask import Flask','Flask'),
            ('api.ts',"import fastify from 'fastify'",'Fastify'),('page.tsx',"import Link from 'next/link'",'Next.js')]:
            self.assertEqual(skills.for_file('Fix it',path,source)[0],target)
        self.assertFalse(skills.for_file('Go for it','notes.md'))
    def test_game_stack(self):
        from project_creation import plan
        for brief,language,guide in [
            ('Build a Three.js project','javascript','Three.js'),
            ('Create a TypeScript Three.js game','typescript','Three.js'),
            ('Write a game in Go','go','Go'),
            ('Build a Golang game','go','Go'),
            ('Make a Rust game','rust','Rust'),
            ('Make a JavaScript game','javascript','JavaScript')]:
            spec=plan(brief)
            self.assertEqual(spec.language,language,brief)
            self.assertIn(guide,skills.for_file(brief,spec.entry))
            self.assertIn(guide,skills.guidance(brief,spec.entry))
        self.assertEqual(skills.for_file('Fix it','game.mjs',"import * as T from 'three'"),['Three.js','JavaScript'])
        self.assertEqual(skills.for_file('Fix it','app.cjs'),['JavaScript'])
        self.assertEqual(skills.for_file('Fix the Three.js server','api.go'),['Go'])
        self.assertIsNone(plan('Explain how I can build a Three.js game'))

    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,IMPULSE_STUDIO_TELEMETRY=d+'/test.json'):
            calls=[]
            telemetry.file_stream('../x',str,calls.append,prefix='src')('content')
            folder=Path(d)/'test.drafts'
            data=json.loads((folder/'current.json').read_text())
            self.assertEqual((folder/data['key']).read_text(),'srccontent')
            self.assertFalse((Path(d)/'x').exists())
            self.assertEqual(calls,['content'])
    def test_multi_file_draft_index(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,IMPULSE_STUDIO_TELEMETRY=d+'/test.json'):
            folder=Path(d)/'test.drafts'
            for name,body in [('src/main.js','draft'),('styles/main.css','color'),('src/main.js','fixed')]:
                telemetry.file_stream(name,str)(body)
            info=json.loads((folder/'current.json').read_text())
            self.assertEqual(info['name'],'src/main.js')
            self.assertEqual({k:(folder/v).read_text() for k,v in info['files'].items()},
                             {'src/main.js':'fixed','styles/main.css':'color'})
            self.assertFalse((Path(d)/'src').exists())

    def test_probes(self):
        dom='<input id="title"><button>Add</button>'
        probes=html_scenario.field_cases('Add titles to a list',dom)
        self.assertEqual(len(set(p['expect'] for p in probes)),2)
        self.assertEqual(html_scenario.field_cases('Add titles to a list',dom+'<input id="author">'),[])
        dom='<input id="units" type="number" value="1"><output>£4.00</output>'
        self.assertEqual(len(html_scenario.field_cases('Live total £4 per seat',dom)),2)
        self.assertFalse(html_scenario.field_cases('Live total £4 per seat plus tax',dom))
    def test_stack(self):
        goal='Build a Next.js Fastify score tracker'
        self.assertTrue(next_stack.supports(goal))
        self.assertFalse(next_stack.supports(goal+' with postgres'))
        self.assertFalse(next_stack.supports('Build a Next.js home page'))
        with self.assertRaises(ValueError):
            next_stack.compile_view(dict(order='original',summary='none',initial=True,actions=[]),{})

    def test_renderer_and_approval(self):
        import project_creation as pc
        from types import SimpleNamespace
        from unittest.mock import Mock
        goal='Create a Fastify and Next.js quantity list'
        spec=pc.plan(goal)
        self.assertEqual(spec.entry,'server.mjs')
        self.assertIsNone(pc.plan('Explain how to '+goal))
        model=SimpleNamespace(resident=Mock(return_value=(None,None)))
        plan=dict(title='Station supplies',noun='SupplyRecord',unit='boxes',
                  order='ascending',summary='sum',initial=3,addLabel='Add supply',
                  actions=[dict(op='decrement',label='Remove'),dict(op='delete',label='Remove')])
        with patch('next_stack.design',return_value=plan),patch('design_lora.select',return_value=None):
            files=next_stack.build(goal,model,lambda _:None)
        page=files['app/workspace/page.tsx'].decode()
        self.assertIn('Subtract one',page)
        self.assertIn('Delete',page)
        self.assertNotIn('SupplyRecord',page)
        self.assertIn('initial=3',page)
        self.assertIn('app/records.ts',files)
        with tempfile.TemporaryDirectory() as tmp, patch('next_stack.build') as builder:
            root=Path(tmp).resolve()
            args=(spec,root,dict(instruction=goal),lambda _:None)
            self.assertEqual(pc.execute(*args,lambda *_:False,lambda _:'skip',lambda:None,False),'skip')
            builder.assert_not_called()
            builder.return_value=files
            result=pc.execute(*args,lambda *_:True,lambda _:'skip',lambda:None,False)
            self.assertIsNone(result['verified'])
            self.assertEqual((root/'app/workspace/page.tsx').read_text(),page)

    def test_non_result(self):
        dom='<button id="mode">Appearance</button>'
        self.assertIsNone(html_scenario.plan('Change appearance',dom,lambda *_:json.dumps(
            dict(steps=['Appearance']*4,expect='Appearance'))))

    @unittest.skipUnless(os.getenv('TACK_CHECK'),'Requires native WebKit checker')
    def test_reversible_theme(self):
        import html_checks
        page="""<html><body><main>Demo</main><button id="appearance">Switch</button>
        <script>document.getElementById('appearance').onclick=()=>{
        const b=document.body;b.style.backgroundColor=b.style.backgroundColor?'':'black'
        }</script></body></html>"""
        probes=html_scenario.scenarios('Toggle between light and dark mode',page,
            lambda *_:self.fail('A structured check is available'))
        self.assertEqual(len(probes),1)
        with patch.object(html_checks,'CHECK',Path(os.environ['TACK_CHECK'])):
            self.assertFalse(html_checks.check(page,probes[0]))
            broken=page.replace("b.style.backgroundColor?'':'black'","'black'")
            self.assertIn('mismatch',html_checks.check(broken,probes[0]))
            inert=page.replace("b.style.backgroundColor?'':'black'","''")
            self.assertIn('mismatch',html_checks.check(inert,probes[0]))
