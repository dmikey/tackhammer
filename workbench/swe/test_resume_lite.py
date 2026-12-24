from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, mock
import json
import resume_lite


class ResumeTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.counts = dict(total=3, predicted=1, graded=0)
        self.stages = []

    def report(self, *args, **kwargs):
        return json.dumps(dict(progress=self.counts)).encode()

    def run_stage(self, args, **kwargs):
        stage = args[3]
        self.stages.append(stage)
        if stage=='predict':
            self.assertEqual(args[-2:], ['--limit','1'])
            self.counts['predicted'] += 1
        else:
            self.assertEqual(self.counts['predicted'],self.counts['total'])
            self.counts['graded'] += 1
        return SimpleNamespace(returncode=0)

    def execute(self, action):
        with mock.patch.object(resume_lite,'admission'), \
             mock.patch.object(resume_lite.subprocess,'check_output',self.report), \
             mock.patch.object(resume_lite.subprocess,'run',action), \
             mock.patch.object(resume_lite.time,'sleep'):
            resume_lite.resume(self.folder)

    def test_partial_restart(self):
        self.execute(self.run_stage)
        self.assertEqual(self.stages,['predict']*2+['check']*3)

    def test_pause(self):
        (self.folder/'pause').touch()
        self.execute(self.run_stage)
        self.assertEqual(self.stages,[])

    def test_shared_cache_falls_back_without_changing_permissions(self):
        cache = self.folder/'vmcache'
        cache.mkdir()
        cache.chmod(0o755)
        wheels = self.folder/'data/wheels'
        wheels.mkdir(parents=True)
        with mock.patch.dict(resume_lite.os.environ, {'TACKHAMMER_VM_CACHE':'bad'}, clear=True):
            env = resume_lite.verifier_environment(self.folder,self.folder/'frozen')
        self.assertNotIn('TACKHAMMER_VM_CACHE',env)
        self.assertEqual(env['TACKHAMMER_WHEEL_CACHE'],str(wheels))
        self.assertEqual(cache.stat().st_mode & 0o777,0o755)

    def test_new_private_cache_and_existing_wheel_override(self):
        with mock.patch.dict(resume_lite.os.environ, {'TACKHAMMER_WHEEL_CACHE':'custom'}):
            env = resume_lite.verifier_environment(self.folder,self.folder/'frozen')
        self.assertEqual(env['TACKHAMMER_VM_CACHE'],str(self.folder/'vmcache'))
        self.assertEqual(env['TACKHAMMER_WHEEL_CACHE'],'custom')

    def test_no_progress(self):
        failed=mock.Mock(return_value=SimpleNamespace(returncode=1))
        with self.assertRaises(RuntimeError):
            self.execute(failed)
        self.assertEqual(failed.call_count,3)

    def test_rolling_grader_starts_once_before_final_check(self):
        work = self.folder/'frozen/runtime/workbench/swe'
        work.mkdir(parents=True)
        (work/'rolling_grades.py').touch()
        (self.folder/'manifest.json').touch()
        with mock.patch.object(resume_lite.subprocess,'Popen') as launch:
            launch.return_value.poll.return_value = None
            def step(args, **kw):
                launch.assert_called_once()
                return self.run_stage(args, **kw)
            self.execute(step)
            self.assertIn('--watch', launch.call_args.args[0])
            self.assertEqual(launch.call_args.kwargs['env']['TACKHAMMER_VM_CACHE'],
                             str(self.folder.resolve()/'live/vmcache'))

    def test_child_can_acquire_batch_ticket(self):
        import fcntl
        from model_slot import ModelSlot
        gate=ModelSlot(self.folder)
        with mock.patch('model_slot.ModelSlot',return_value=gate):
            with resume_lite.admission('predict'), gate._open('batch') as child:
                fcntl.flock(child,fcntl.LOCK_EX|fcntl.LOCK_NB)
