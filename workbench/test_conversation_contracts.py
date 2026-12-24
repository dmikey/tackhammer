import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import hashlib
import asyncio
import profiles
import official_skills
import public_evidence as evidence
import outline


class Contracts(unittest.TestCase):
    def test_plan_intent(self):
        from turn_planner import plan
        for start in ("Let's","Let’s","Please","Can we","Help me"):
            for task in ('outline a six-part tale','plan 5 phases of a campaign'):
                self.assertEqual(plan(dict(instruction=f'{start} {task}')).route,'plan')
        self.assertNotEqual(plan(dict(instruction='Plan an app and then build it')).route,'plan')
        self.assertEqual(outline.gaps('Outline four episodes','1. Opening\n3. Choice'),[2,4])

    def test_plan_thread(self):
        goal='Outline three episodes about a ship'
        history=[dict(user=goal,assistant='Outline')]
        self.assertEqual(outline.reference(history,'Move to episode two')[0],goal)
        self.assertIsNone(outline.reference(history,'Describe another recipe'))
        history.append(dict(user='Look at the project',observation='files'))
        self.assertIsNone(outline.reference(history,'Move to episode two'))

    def test_coverage(self):
        replies=iter(['Sea — The ship sets out from the east bank in a storm.',
                      'Sea — The river runs dry and the hull suddenly cracks.',
                      'Anchor — The tide turns and the crew abandons their deck.',
                      'Home — They trade the cargo for a path back to shore.'])
        goal="Let's plan a three-episode tale, 8 minutes per episode"
        result=outline.outline(goal,lambda *_:next(replies),lambda *_:None)
        self.assertIn('24 minutes total',result)
        self.assertNotIn('hull',result)
        self.assertIn('3. Home',result)

    def test_retry_bound(self):
        calls=[]
        def draft(*args):
            calls.append(1)
            return 'Oars — The ship sails off and never comes back again.'
        result=outline.outline('Outline 4 episodes',draft,lambda *_:None)
        self.assertEqual(len(calls),4)
        self.assertIn('stopped',result)


class Skills(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home=Path(folder.name).resolve()
        self.enterContext(patch.object(profiles,'HOME',self.home))
        self.orig='---\nname: sample\ndescription: Prepare a draft\n---\nCreate a draft.\n'
        self.body=self.orig
        self.calls=0
        self.spec=dict(name='sample',uri='sample://plain')
        self.entry=dict(id='example',skills=[self.spec])
        self.target=self.home/'skills/sample/SKILL.md'

    async def read_resource(self,uri):
        self.calls+=1
        return SimpleNamespace(contents=[SimpleNamespace(text=self.body)])

    async def sync(self,approved=None):
        self.spec['sha256']=hashlib.sha256((approved or self.body).encode()).hexdigest()
        return await official_skills.sync(self,self.entry)

    async def test_managed_update_and_disable(self):
        self.assertIn('installed',await self.sync())
        self.assertEqual(profiles.slash('', '/sample ok'),'$sample ok')
        self.assertIn('current',await self.sync())
        self.assertEqual(self.calls,1)
        self.body+='Use prose.'
        self.assertIn('updated',await self.sync())
        self.assertEqual(self.target.read_text(),self.body)
        self.target.rename(self.target.with_suffix('.md.disabled'))
        self.assertIn('preserved',await self.sync())
        self.assertIsNone(profiles.slash('','/sample'))

    async def test_tampering_and_local_changes(self):
        self.assertIn('unavailable',await self.sync('other'))
        self.assertFalse(self.target.exists())
        await self.sync()
        self.target.write_text('user edit')
        self.assertIn('preserved',await self.sync())
        self.assertEqual(self.target.read_text(),'user edit')

    async def test_no_symlinks(self):
        (self.home/'skills').symlink_to(self.home)
        self.assertIn('preserved',await self.sync())
        self.assertFalse(self.target.exists())

    async def test_no_permissions_or_chat_update(self):
        import mcp_bridge
        for policy,saved,settings in [('Preview only',True,True),('Auto',False,True),('Ask first',True,False)]:
            with self.assertRaises(PermissionError):
                await mcp_bridge.execute('/mcp https://example.org update-skills example','',policy,saved=saved,settings=settings)


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name).resolve()/'public.db'
        self.enterContext(patch.object(evidence,'DB',self.db))
        import numpy as np
        model=SimpleNamespace(encode=lambda docs:np.array([[1]+[0]*255]*len(docs),dtype=np.float32))
        self.enterContext(patch.object(evidence,'encoder',return_value=model))
        self.rows=[('Python 3.12 iterator protocol uses next to fetch one value at a time.',
                    dict(title='Iterator protocol',url='https://docs.python.org/3.12/iterators'))]

    def test_ttl_recall_version(self):
        from live_skills import dispatch
        with patch('time.time',return_value=200000):
            evidence.remember('Python 3.12 iterator protocol',self.rows)
            evidence.remember('Python 3.12 iterator protocol',self.rows)
            self.assertIsNone(evidence.recall('Python 3.10 iterator protocol'))
            self.assertIsNone(evidence.recall('latest Python 3.12 iterator protocol'))
            self.assertIsNone(evidence.recall('Apple silicon'))
            with patch('web_search.search',side_effect=AssertionError):
                result=dispatch(dict(instruction='How does the Python 3.12 iterator protocol work?'),False,lambda _:None)
            self.assertEqual(result['links'][0]['url'],self.rows[0][1]['url'])
            with evidence.database() as db:
                self.assertEqual(db.execute('select count(*) from passages').fetchone()[0],1)
        with patch('time.time',return_value=200000+evidence.TTL):
            self.assertIsNone(evidence.recall('Python 3.12 iterator protocol'))

    def test_private_and_volatile(self):
        for text in ('my project','private token','weather today','latest news','contact a@example.org'):
            evidence.remember(text,self.rows)
        self.assertFalse(self.db.exists())
        for url in ('https://example.org/?key=x','https://localhost/a','https://127.0.0.1/a',
                    'https://user@host.net','file:///etc/passwd','https://a.example.org/#key'):
            self.assertFalse(evidence.public(url))

    def test_capacity(self):
        with patch.object(evidence,'LIMIT',1):
            for i in range(3):
                self.rows[0][1]['url']+=str(i)
                evidence.remember('Python iterators',self.rows)
            with evidence.database() as db:
                self.assertEqual(db.execute('select count(*) from passages').fetchone()[0],1)
