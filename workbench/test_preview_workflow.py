from unittest import TestCase
from unittest.mock import Mock,patch
import preview_workflow as flow


class Workflow(TestCase):
    def setUp(self):
        self.request=dict(operation='chat',mode='Automatic',session_id='owner',root='/test',
                          _interactive=True,network_allowed=True,preview_bridge=True,permissions='Auto')
        self.server=Mock(project_url='http://127.0.0.1:8000/'+'a'*32+'/')
        self.server.fileno.return_value=-1
        self.observe=Mock(return_value='Juniper')
        self.wait=Mock()

    def run_goal(self,text,plan,**flags):
        self.actions=[]
        self.active=None
        def dispatch(req,task):
            self.actions.append(task)
            if task=='server':self.active=self.server
            if task=='/stop-preview':self.active=None
            return dict(verified=True,answer=task,_console_output='Juniper',preview_url=self.server.project_url
                        if task in ('server','preview-open') else None)
        with patch('preview_state.owned',side_effect=lambda req:self.active):
            return flow.execute(dict(self.request,instruction=text,**flags),Mock(return_value=plan),
                                dispatch,Mock(),observe=self.observe,sleep=self.wait)

    def test_subset(self):
        result=self.run_goal('Launch the server on port 4100, then check server status','start status')
        self.assertTrue(result['verified'])
        self.assertEqual(self.actions,['server','preview-status'])
        self.wait.assert_called_once()
        self.observe.assert_not_called()

    def test_varied_payload(self):
        result=self.run_goal('Build a JavaScript app that prints Juniper, start it and show it in the browser','create start open')
        self.assertTrue(result['verified'])
        self.assertEqual(self.actions,['new-console','server','preview-open'])
        self.observe.assert_called_once_with(self.server.project_url)

    def test_model_cannot_add_effects(self):
        for plan in ('start open stop','open start','start start','start'):
            self.assertFalse(self.run_goal('Start the server then open it',plan)['verified'])
            self.assertEqual(self.actions,[])

    def test_permissions_and_negation(self):
        for flags in (dict(permissions='Preview only'),dict(network_allowed=False),dict(scheduled_delivery=True)):
            self.assertIsNone(self.run_goal('Start the server then stop it','start stop',**flags))
        self.assertIsNone(self.run_goal('Do not start the server then stop it','start stop'))
        self.assertEqual(self.actions,[])

    def test_browser_failure(self):
        self.observe.return_value=''
        r=self.run_goal('Run the server, open the preview, then stop it','start open stop')
        self.assertFalse(r['verified'])
        self.assertEqual(self.actions,['server','preview-open'])

    def test_no_action_from_quoted_output(self):
        self.assertIsNone(flow.clauses('Write a Node app that prints "hi, start it and stop it"'))

    def test_wrong_page_blocks_completion(self):
        self.observe.return_value='Something else'
        r=self.run_goal('Build a JavaScript app that prints Juniper, start it and show it in the browser','create start open')
        self.assertFalse(r['verified'])

class DirectPreview(TestCase):
    def test_exact_control_uses_executor_without_model(self):
        request=dict(operation='chat', mode='Automatic', session_id='direct',
                     root='/test', _interactive=True, network_allowed=True,
                     preview_bridge=True, permissions='Ask first',
                     instruction='Please launch the server on port 6423')
        planner=Mock(side_effect=AssertionError('unnecessary inference'))
        executor=Mock(return_value=dict(verified=False,answer='Declined'))
        self.assertEqual(flow.execute(request,planner,executor,Mock()),executor.return_value)
        executor.assert_called_once_with(request,'server')
        for change in [dict(root=''),dict(network_allowed=False),dict(attachments=['x']),
                       dict(pending_tool=True),dict(scheduled_delivery=True),
                       dict(instruction='Explain how to start the server'),
                       dict(instruction='Do not start the server')]:
            self.assertIsNone(flow.execute(dict(request,**change),planner,executor,Mock()))
        self.assertEqual(executor.call_count,1)
