import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

import project_agent
import site_preview
import vm_preview
from preview_state import owned, probe


class Watch(unittest.TestCase):
    def test_backoff(self):
        now=[0]
        guest=Mock(port=4000)
        guest.get.side_effect=[(503,'text/plain',b'warming')]*7+[(200,'text/plain',b'ok')]
        progress=Mock()
        result=vm_preview.wait_ready(guest,progress,clock=lambda:now[0],sleep=lambda n:now.__setitem__(0,now[0]+n))
        self.assertEqual(result,(200,b'ok'))
        self.assertTrue(progress.called)
        self.assertLess(now[0],12)
        guest.get.side_effect=None
        guest.get.return_value=(503,'text/plain',b'')
        with self.assertRaisesRegex(RuntimeError,'not ready'):
            vm_preview.wait_ready(guest,progress,seconds=1,clock=lambda:now[0],sleep=lambda n:now.__setitem__(0,now[0]+n))

    def test_no_arbitrary_code_or_output(self):
        for src in (b'console.log(process.env)', b'console.log("one"); process.exit()',b'console.log("a"+"b")'):
            self.assertIsNone(vm_preview.console_preview({'index.js':src}))
        self.assertIsNone(vm_preview.console_preview({'index.js':b'console.log("Hi")','server.js':b''}))

    @unittest.skipUnless(os.getenv('TACKHAMMER_GUEST'),'requires signed guest')
    def test_live(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            self.addCleanup(site_preview.stop)
            req=dict(root=str(root),session_id='demo',network_allowed=True,permissions='Auto')
            import engine
            def call(text):
                return engine.handle(dict(req,instruction=text,operation='chat',mode='Automatic',_interactive=True))
            _,_,files,_=project_agent.console_starter.project('write me a NodeJS app that says “Hello World”')
            for name,data in files.items():(root/name).write_bytes(data)
            first=call('start the server')
            self.assertTrue(first.get('verified'),first)
            self.assertIn('temporary',first['answer'])
            self.assertEqual(files,project_agent.project_files(root))
            time.sleep(6)
            self.assertEqual(first['preview_url'],call('start the server')['preview_url'])
            self.assertEqual(probe(owned(req))[1],200)
            self.assertEqual(first['preview_url'],call('open it in the browser')['preview_url'])
            self.assertIn('HTTP 200',call('is it still running?')['answer'])
            call('/stop-preview')
            self.assertFalse(owned(req))
            (root/'index.js').write_text('process.exit(7)')
            self.assertIn('exit code 7',call('start the server')['answer'])
            (root/'index.js').write_text('setTimeout(()=>require("http").createServer((q,r)=>r.end("up")).listen(+process.env.PORT,"127.0.0.1"),5500);setTimeout(()=>process.exit(0),11000)')
            self.assertTrue(call('start the server')['verified'])
            end=time.monotonic()+15
            while owned(req) and time.monotonic()<end:time.sleep(.5)
            self.assertFalse(owned(req))


class RemoteWatch(unittest.TestCase):
    def test_submission_followed_without_resubmission(self):
        from autonomous_job import follow
        status=dict(name='job_wait',digest='d',read_only=True,
                    schema=dict(required=['job_id'],properties={'max_wait_seconds':dict(type='integer',maximum=12)}))
        job=dict(output=dict(job_id='j6',state='queued'))
        exchange=Mock(return_value=dict(output=dict(job_id='j6',state='completed',summary='Rendered 5 frames')))
        def attempt(prompt,name='render_submit',result=job):
            return follow(dict(instruction=prompt),0,exchange,Mock(),result,[status],'s',origin=dict(name=name))
        for prompt in ('Start the render without waiting','Just start the render','Start, do not poll'):
            self.assertIsNone(attempt(prompt))
        self.assertIsNone(attempt('Start rendering','get_run_status'))
        self.assertIsNone(attempt('Start rendering',result=dict(job,refs={'job_id':'j5'})))
        exchange.assert_not_called()
        self.assertTrue(attempt('Render this animation')['verified'])
        exchange.assert_called_once_with(0,kind='call',name='job_wait',digest='d',arguments={'job_id':'j6','max_wait_seconds':12})

    def test_slow_service_and_pause(self):
        from autonomous_job import monitor
        job=dict(output=dict(job_id='r',status='running'))
        for state in ('completed','cancelled','needs_input'):
            start=Mock(return_value=job)
            wait=Mock(side_effect=[job]*34+[dict(output=dict(job_id='r',status=state))])
            verify=Mock(return_value='Verified output')
            out=monitor(start,wait,verify,Mock(),key='job_id',server='s',sleep=Mock())
            self.assertEqual(out['_receipt'],dict(completed='verified',cancelled='failed',needs_input='waiting')[state])
            self.assertEqual(wait.call_count,35)
            self.assertEqual(verify.called,state=='completed')
            start.assert_called_once()

    def test_stale_monitor_cannot_stop_replacement(self):
        from unittest.mock import patch
        server=Mock()
        with patch.object(site_preview,'_current',(server,Mock())):
            site_preview.stop(expected=Mock())
            server.shutdown.assert_not_called()
