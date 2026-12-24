import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

import project_checkpoint as cp
import project_creation as pc


class ProjectTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        p=patch.object(cp,'BASE',self.root/'state')
        p.start()
        self.addCleanup(p.stop)
        self.req=dict(operation='chat',instruction='Create a site in NodeJS with a front end and comments',
                      session_id='session-39874',root=str(self.root),permissions='Auto')
        self.job=cp.Project(self.req,self.root)

    def run_file(self,job,decoder):
        return cp.generate(job,'page.js','brief',None,Mock(decode=lambda ids:str(len(ids))),
            decoder,lambda *_:[1]*1000,lambda _:None,lambda _:None,'model')

    def test_many_windows(self):
        sizes=[]
        def decode(*a,**kwargs):
            size=a[-1]
            sizes.append(size)
            self.assertEqual(len(kwargs['prompt_ids'])+size,4096)
            return dict(ids=[len(sizes)]*size if len(sizes)<=10 else [5],seconds=1,peak=1)
        # Vary each position so the synthetic output isn't a repeated sequence.
        def varied(*a,**kwargs):
            row=decode(*a,**kwargs)
            row['ids']=[len(sizes)*10000+i for i in range(len(row['ids']))]
            return row
        result=self.run_file(self.job,varied)
        self.assertEqual(len(result['ids']),3096+9*1024+1)

    def test_interrupt_restart(self):
        def stop(*args,**kw):
            if len(kw['prompt_ids'])>1000:raise KeyboardInterrupt
            return dict(ids=list(range(args[-1])),seconds=1,peak=1)
        with self.assertRaises(KeyboardInterrupt):self.run_file(self.job,stop)
        restored=cp.Project(self.req,self.root)
        decode=Mock(return_value=dict(ids=[10],seconds=1,peak=1))
        self.assertEqual(self.run_file(restored,decode)['ids'],list(range(3096))+[10])
        self.assertEqual(decode.call_args.kwargs['prompt_ids'][-1],3095)
        restored.finish()
        self.assertFalse(restored.path.exists())

    def test_permission_boundaries(self):
        self.job.save()
        follow=dict(self.req,instruction='continue',permissions='Ask first')
        self.assertEqual(cp.resume(follow)['permissions'],'Ask first')
        self.assertEqual(cp.resume(follow)['instruction'],self.req['instruction'])
        for kw in (dict(history=[dict(user='Other topic')]),dict(session_id='another-thread'),dict(root='/other'),dict(attachments=['file'])):
            self.assertEqual(cp.resume(dict(follow,**kw))['instruction'],'continue')
        self.assertEqual(self.job.path.stat().st_mode&0o777,0o600)

    def test_loop(self):
        with self.assertRaises(cp.Paused):
            self.run_file(self.job,lambda *a,**k:dict(ids=[1]*a[-1],seconds=1,peak=1))

    def test_web_sites(self):
        for word in ('website','web portal','site in NodeJS','front end','full-stack application'):
            self.assertTrue(pc.http_goal('Create a '+word))
        self.assertFalse(pc.http_goal('Write a terminal calculator in Node.js'))

    def test_recover_helpers_after_restart(self):
        import project_agent
        target=self.root/'target'
        target.mkdir()
        req=dict(self.req,instruction='Build a Python app that calculates tax',mode='Automatic',root=str(target))
        with patch('plan_review.module_plan',return_value={'tax.py':'def tax(amount)'}) as planner, patch(
                'engineering.draft_file',side_effect=['def tax(amount): return amount * .1',KeyboardInterrupt,
                'from tax import tax\nprint(tax(20))']) as draft, patch(
                'tool_guest.manifest',return_value=Path(__file__)),patch('tool_guest.run',return_value=(0,'')):
            with self.assertRaises(KeyboardInterrupt):project_agent.run(req,lambda *_:None,None,None,lambda:None)
            self.assertFalse(list(target.iterdir()))
            project_agent.run(cp.resume(dict(req,instruction='resume')),lambda *_:None,None,None,lambda:None)
            self.assertEqual(planner.call_count,1)
            self.assertEqual(draft.call_count,3)
            self.assertTrue((target/'tax.py').exists())
            self.assertFalse(cp.location(req).exists())
