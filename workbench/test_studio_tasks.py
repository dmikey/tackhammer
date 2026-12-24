from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from studio_tasks import Studio,execute

class Tasks(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name).resolve()
        self.repo=root/'repo'
        self.repo.mkdir()
        self.home=root/'queue'
        self.git('init','-q')
        (self.repo/'note').write_text('initial')
        self.git('add','note')
        self.git('-c','user.name=Fixture','-c','user.email=test@example.invalid','commit','-qm','fixture')
        (self.repo/'note').write_text('user draft')
        self.s=Studio(self.home)
        self.addCleanup(self.s.db.close)
    def git(self,*args):
        return subprocess.check_output(['/usr/bin/git',*args],cwd=self.repo,text=True)
    def worker(self):
        return subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('studio_tasks.py')),
                                 '--home',str(self.home),'worker','--once'],stdout=subprocess.DEVNULL)
    def test_crash(self):
        task=self.s.create(self.repo,'preserve progress')
        self.s.enqueue(task,'echo once')
        code="""import sys,time
from studio_tasks import Studio
import studio_tasks
def block(root,*args):
    (root/'progress').write_text('once')
    time.sleep(30)
studio_tasks.execute=block
Studio(sys.argv[1]).step()"""
        p=subprocess.Popen([sys.executable,'-B','-c',code,str(self.home)],cwd=Path(__file__).parent)
        marker=self.home/task/'progress'
        try:
            for _ in range(100):
                if marker.exists():break
                time.sleep(.05)
            self.assertEqual(marker.read_text(),'once')
            self.s.recover()
            self.assertEqual(self.s.status()[0]['state'],'running')
        finally:
            p.kill()
            p.wait()
        other=Studio(self.home)
        self.addCleanup(other.db.close)
        self.assertIsNone(other.step())
        self.assertEqual(other.logs(task)[0]['state'],'interrupted')
        self.assertEqual(other.status()[0]['state'],'paused')
        self.assertEqual(marker.read_text(),'once')
        other.enqueue(task,'cat progress')
        with patch('studio_tasks.execute',return_value=(0,'once')) as run:
            other.step()
            self.assertIsNone(other.step())
            run.assert_called_once()
    def test_blocked(self):
        task=self.s.create(self.repo,'protect files')
        with self.assertRaises(ValueError):self.s.enqueue(task,'token=secret')
        (self.home/task/'.env').write_text('fixture')
        self.s.enqueue(task,'true')
        with patch('studio_tasks.execute') as run:
            self.s.step()
            run.assert_not_called()
        self.assertEqual(self.s.logs(task)[0]['state'],'paused')
    def test_pinned(self):
        base=self.git('rev-parse','HEAD').strip()
        task=self.s.create(self.repo,'branch',base)
        self.assertEqual((self.home/task/'note').read_text(),'initial')
        self.assertEqual(self.git('-C',str(self.home/task),'branch','--show-current').strip(),'codex/'+task)
        self.s.enqueue(task,'false')
        with self.assertRaises(ValueError):self.s.enqueue(task,'echo duplicate')
        with patch('studio_tasks.execute',return_value=(7,'token=secret')):
            self.s.step()
        self.assertEqual(self.s.logs(task)[0]['code'],7)
        self.assertNotIn('secret',self.s.logs(task)[0]['output'])
    def test_docker_arguments(self):
        with patch('studio_tasks.shutil.which',return_value='/bin/docker'),patch('studio_tasks.subprocess.run',return_value=subprocess.CompletedProcess([],0,b'ok')) as run:
            self.assertEqual(execute(self.repo,'echo fixture','docker'),(0,'ok'))
            args=run.call_args.args[0]
            for flag in ['--network=none','--read-only','--pids-limit=64','--pull=never']:
                self.assertIn(flag,args)
    @unittest.skipUnless(os.getenv('STUDIO_LIVE_VM')=='1','requires Apple Virtualization')
    def test_parallel_vm(self):
        ids=[self.s.create(self.repo,name) for name in ['red','blue']]
        for task,value in zip(ids,['red','blue']):
            self.s.enqueue(task,'test "$(cat note)" = initial && echo '+value+' > note && echo '+value+' >> count')
        processes=[self.worker() for _ in ids]
        self.assertEqual([p.wait(timeout=60) for p in processes],[0,0])
        for task,value in zip(ids,['red','blue']):
            self.assertEqual(self.s.logs(task)[0]['code'],0,self.s.logs(task))
            self.assertEqual((self.home/task/'note').read_text().strip(),value)
            self.assertEqual((self.home/task/'count').read_text(),value+'\n')
            changes=self.s.diff(task)
            self.assertIn('+'+value,changes)
            self.assertIn("New file: 'count'",changes)
        self.assertEqual((self.repo/'note').read_text(),'user draft')
        reopened=Studio(self.home)
        self.addCleanup(reopened.db.close)
        self.assertIsNone(reopened.step())
        reopened.enqueue(ids[0],'cat note; echo IMPULSE_BASH_EXIT=0; exit 9')
        self.assertEqual(self.worker().wait(timeout=60),0)
        self.assertEqual(reopened.logs(ids[0])[-1]['code'],9)
        self.assertEqual(reopened.logs(ids[0])[-1]['output'],'red\nIMPULSE_BASH_EXIT=0')
        self.assertEqual(len(reopened.logs(ids[1])),1)
