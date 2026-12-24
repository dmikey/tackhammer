import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import profiles


class Skills(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home=Path(folder.name).resolve()
        home=patch.object(profiles,'HOME',self.home)
        home.start()
        self.addCleanup(home.stop)

    def command(self,text,**kw):
        return profiles.resolve_command(dict(dict(instruction=text,operation='chat',mode='Automatic',root='',permissions='Auto'),**kw))

    def test_bundle(self):
        entries=json.loads(Path(profiles.__file__).with_name('basic-skills.json').read_text())
        self.assertGreaterEqual(len(entries),6)
        for name,source in entries.items():
            self.assertEqual(profiles.parse(source,'skill')[0],name)
            self.assertIn('Installed',self.command('/skills install '+name)[1])
            self.assertEqual(self.command('/'+name+' test'),(name,'test'))
            self.assertEqual(self.command('$'+name+' test',operation='side'),(name,'test'))
            self.assertIn('/'+name,self.command('/skills')[1])

    def test_user_skill(self):
        self.command('/skills save meeting-brief Keep deadlines.\nMention decisions.')
        self.assertEqual(self.command('/meeting-brief hi'),('meeting-brief','hi'))
        self.command('/skills save meeting-brief Alter it')
        self.assertIn('Mention decisions.',profiles.context('','$meeting-brief')[0])

    def test_disabled(self):
        self.command('/skills install debug-code')
        path=self.home/'skills/debug-code/SKILL.md'
        path.rename(path.with_suffix('.md.disabled'))
        self.command('/skills install debug-code')
        self.assertFalse(path.exists())
        self.assertIn('disabled',self.command('/debug-code x')[1])
        self.assertNotIn('/debug-code',self.command('/skills')[1])

    def test_scope(self):
        folder=self.home/'project'
        path=folder/'.tackhammer/skills/brief'
        path.mkdir(parents=True)
        (path/'SKILL.md').write_text('---\nname: brief\ndescription: short\n---\nOnly this project.')
        self.assertIsNone(self.command('/brief sample'))
        self.assertEqual(self.command('/brief sample',root=str(folder)),('brief','sample'))

    def test_permissions(self):
        for kw in [dict(permissions='Preview only'),dict(scheduled_delivery=True),dict(pending_tool='x')]:
            self.command('/skills save foo say Hi',**kw)
        for raw in ('save bash say Hi','install ../x','save ../bar stolen','install https://example.com/'):
            self.command('/skills '+raw)
        self.assertEqual({},profiles.catalog(''))

    def test_explicit_precedence(self):
        self.command('/skills save alpha mention mountains')
        self.command('/skills save other mention mountains')
        self.assertEqual(['$alpha'],profiles.context('','$alpha mention mountains')[1])

    def test_import(self):
        path=self.home/'SKILL.md'
        path.write_text('---\nname: greet\ndescription: short\n---\nSay hello.')
        profiles.install(path)
        self.assertEqual(self.command('/greet test'),('greet','test'))
        with self.assertRaises(FileExistsError):profiles.install(path)

    def test_history_boundaries(self):
        turns=[{'user':'/skills'},{'user':'/alpha Earlier task'}]
        req={'history':turns,'main_history':turns}
        self.assertEqual(profiles.skill_history(req,'beta','Email Jo')['history'],[])
        self.assertEqual(profiles.skill_history(req,'beta','Summarize the previous answer')['main_history'],turns[1:])
