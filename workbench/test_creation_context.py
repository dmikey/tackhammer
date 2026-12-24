import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
import conversation_plan
import engine
import plan_review
import project_creation as creation


class CreationContextTests(TestCase):
    prompt = 'write a recipe tracker, that uses nodejs'

    def test_open_subjects(self):
        for goal, language in [
                (self.prompt,'javascript'),
                ('Build me an invoice reconciler powered by Rust','rust'),
                ('Create a Go log scrubber','go'),
                ('Could you make a sensor console which runs on Python?','python'),
                ('Write a small app that uses C++','c++')]:
            with self.subTest(goal=goal):
                self.assertEqual(creation.plan(goal).language,language)

    def test_no_implicit_project(self):
        for goal in ['write a poem that uses Python','create a note about a Go server',
                     'make a go of it','write a guide to building an app in Rust',
                     'write a service that says "using Node.js"',
                     'write a service that uses Python or Go','create a.txt using Python',
                     'build it in Python','write a report that uses Node.js',
                     'write a patch for the parser in Python','update my app using Rust']:
            with self.subTest(goal=goal):
                self.assertIsNone(creation.plan(goal))

    def test_retry_and_followup_dispatch(self):
        prior = dict(user='Plan a weather dashboard',assistant='What language?',response_state='waiting')
        for text,history,expected in [
                (self.prompt,[],self.prompt),
                (self.prompt,[dict(user=self.prompt,assistant='No editable source',outcome='needs-work')],self.prompt),
                (self.prompt,[prior],self.prompt),
                ('build it in Python',[prior],'build a weather dashboard in Python')]:
            with self.subTest(text=text), TemporaryDirectory() as root, patch(
                    'project_creation.generate',return_value=dict(route='Project agent',answer='intercepted')) as generate:
                result=engine.handle(dict(operation='chat',mode='Automatic',instruction=text,
                    root=root,history=history,_interactive=True,permissions='Preview only'))
                self.assertEqual(result['route'],'Project agent')
                generate.assert_called_once()
                self.assertEqual(generate.call_args.args[2]['instruction'],expected)
                self.assertFalse(list(Path(root).iterdir()))

    def test_no_replay_or_guessing(self):
        turn = dict(user='Plan a finance dashboard',assistant='What language?')
        for patch_fields in [dict(response_state='verified'),dict(response_state='blocked'),
                             dict(observation='saved'),dict(origin_chat=True),dict(user='Plan a game only'),
                             dict(user='Plan a map or a calendar'),dict(assistant='A CLI or a website?'),
                             dict(user='Plan a game and send it'),dict(user='Hello')]:
            req=dict(instruction='build it in Go',history=[dict(turn,**patch_fields)],_interactive=True)
            self.assertIsNone(creation.resolve_subject(req),patch_fields)

    def test_independent_turn_after_choice(self):
        judge=Mock(return_value='WRITE')
        for text in ['write a poem that rhymes','find a book which covers astronomy',self.prompt]:
            self.assertIsNone(conversation_plan.classify(dict(instruction=text,history=[
                dict(user='Draft an email',assistant='Formal or casual?',response_state='waiting')]),judge))
        judge.assert_not_called()

    def test_discovery_in_plan(self):
        with TemporaryDirectory() as root, patch('engineering_skills.guidance',return_value='x'*800), patch(
                'tool_guest.manifest',return_value=Path(root)/'missing'):
            judge=Mock(return_value='{}')
            req=dict(instruction='Build an expense ledger using Python',mode='Automatic')
            with plan_review.turn(req,judge,lambda _:None):
                creation.generate(creation.plan(req['instruction']),Path(root),req,lambda _:None,
                                  lambda *_:False,lambda _:None,None,False)
            context=json.loads(judge.call_args.args[1])['proposal']['capabilities']
            self.assertFalse(context['runtime_check'])
            self.assertEqual(len(context['guidance']),480)
            self.assertFalse(list(Path(root).iterdir()))

    def test_scope_cannot_expand_permissions(self):
        from turn_planner import plan
        for goal, label, route in [
                ('Write a Rust haiku','TEXT','discuss'),
                ('Make a Python cheat sheet','TEXT','discuss'),
                ('Build a travel journal using Swift','ASK','clarify-project'),
                (self.prompt,'PROJECT','review'),
                (self.prompt,'execute command','clarify-project')]:
            judge=Mock(return_value=label)
            req=dict(instruction=goal,history=[dict(user='Old private topic')])
            self.assertEqual(plan(req,judge).route,route)
            judge.assert_called_once()
            self.assertNotIn('private topic',judge.call_args.args[1])
        judge=Mock(return_value='PROJECT')
        plan(dict(instruction='Explain a Ruby application'),judge)
        judge.assert_not_called()

    def test_missing_exports_are_not_dynamic_exports(self):
        files={'index.js':b"const { convert } = require('./helper');",
               'helper.js':b'function convert(x) { return x; }'}
        with self.assertRaises(ValueError):
            creation.link_modules(files,'index.js',lambda _:None)
        files['helper.js']+=b'\nexports.convert = convert;'
        creation.link_modules(files,'index.js',lambda _:None)

    def test_link_by_actual_exports(self):
        files={'index.js':b"const { load, save } = require('./helpers');",
               'helpers.js':b"module.exports = { format };",
               'db.js':b"module.exports = { load, save };"}
        creation.link_modules(files,'index.js',lambda _:None)
        self.assertIn(b"require('./db')",files['index.js'])
        files['index.js']=b"const { load } = require('./helpers');"
        files['other.js']=b'module.exports = { load };'
        with self.assertRaises(ValueError):
            creation.link_modules(files,'index.js',lambda _:None)
        self.assertIn(b"require('./helpers')",files['index.js'])
        files['helpers.js']=b'module.exports = factory();'
        creation.link_modules(files,'index.js',lambda _:None)
        self.assertIn(b"require('./helpers')",files['index.js'])
