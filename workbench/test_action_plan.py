import unittest
import tempfile
import subprocess
from pathlib import Path
from unittest.mock import patch
import engine
from live_skills import select as live_lookup


class Plan(unittest.TestCase):
    def test_current(self):
        for phrase in ['Weather Yankton SD','How cold is it in Yankton SD?',
                       'Yankton SD weather today','Temperature for Yankton SD now',
                       'Can you check the weather in Yankton SD for me?',
                       'What is the weather like in Yankton SD?', 'Is it raining in Yankton SD?']:
            self.assertEqual(live_lookup(phrase),('conditions','Yankton SD'),phrase)

    def test_local(self):
        for phrase in ['Build a weather app','Weather API in my project','Read weather.py',
                       'Explain weather patterns','No web search for weather in London',
                       'Weather in Seattle without searching','What changed in this repo?']:
            self.assertIsNone(live_lookup(phrase),phrase)

    def test_steps(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(['git','init','-q',folder],check=True)
            root=Path(folder)
            (root/'Cargo.toml').write_text('[package]')
            def chat(text):
                return engine.handle(dict(operation='chat',root=folder,mode='Automatic',
                    permissions='Auto',network_allowed=False,instruction=text))
            with patch('tool_guest.manifest',return_value=root/'Cargo.toml'), patch('engine.local_chat',side_effect=AssertionError), patch('tool_guest.run',return_value=(0,'passed')) as run:
                result=chat('Check git status, run tests, then show the diff')
                self.assertIn('Cargo.toml',result['answer'])
                self.assertIn('exit 0',result['answer'])
                self.assertIn('diff',result['answer'].lower())
                run.assert_called_once()
                run.return_value=(1,'failed')
                result=chat('Run tests then build this project')
                self.assertIn('exit 1',result['answer'])
                self.assertEqual(run.call_count,2)
                result=chat('Run tests then push to GitHub')
                self.assertEqual(run.call_count,2)

    def test_missing_city(self):
        req=dict(root='',mode='Automatic',permissions='Ask first',network_allowed=True)
        with patch('engine.local_chat',side_effect=AssertionError):
            result=engine.handle(dict(req,operation='chat',instruction='How is the weather today?'))
            self.assertEqual(result['pending_tool'],'conditions')
            result=engine.handle(dict(req,operation='chat',instruction='Yankton SD',pending_tool='conditions'))
            self.assertEqual(result['web_query'],'Yankton SD')

    def test_manifest_driven_steps(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            config=root/'package.json'
            config.write_text('{}')
            req=dict(operation='chat',root=folder,mode='Automatic',permissions='Auto',
                     network_allowed=False,instruction='Make sure this works')
            with patch('tool_guest.manifest',return_value=config),patch('tool_guest.run',return_value=(0,'ok')) as run:
                result=engine.handle(req.copy())
                self.assertEqual([call.args[1] for call in run.call_args_list],['check','test'],result)
                run.reset_mock()
                run.return_value=(1,'syntax error')
                result=engine.handle(req.copy())
                self.assertIn('stopped',result['answer'])
                run.assert_called_once()

    def test_skill_without_router_changes(self):
        from live_skills import SKILLS,Lookup
        run=lambda query:dict(answer='Verified '+query,links=[dict(url='https://example.org')])
        test=Lookup('Example',lambda text:'widget' if text=='Inspect widget' else None,run,'Check catalog','What item?')
        with patch.dict(SKILLS,{'catalog':test}):
            req=dict(root='',permissions='Ask first',network_allowed=True,mode='Automatic')
            plan=engine.handle(dict(req,operation='chat',instruction='Inspect widget'))
            self.assertEqual(plan['provider'],'Example')
            result=engine.handle(dict(req,operation='lookup',lookup_id=plan['lookup_id'],online_approved=True,instruction=plan['web_query']))
            self.assertEqual(result['answer'],'Verified widget')
