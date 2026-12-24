import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock,patch

import engine
import inspection


class LiveInspection(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.req=dict(root=str(self.root),operation='chat',mode='Automatic',instruction='',
                      permissions='Preview only',relative='',needle='',replacement='',history=[])
        self.file=self.root/'notes.txt'
        self.file.touch()

    def turn(self,text,operation='chat'):
        with patch('engine.workspace_choice',return_value='READ'):
            result=engine.handle(dict(self.req,operation=operation,instruction=text))
        self.assertNotIn('error',result)
        self.req['history'].append(dict(user=text,assistant=result['answer'],
            observation=result.get('observation'),retry_paths=result.get('retry_paths'),
            source_paths=[s['path'] for s in result.get('sources',[])]))
        return result['answer']

    def test_live_refresh_without_model_or_cached_excerpt(self):
        with patch('engine.resident',side_effect=AssertionError),patch('workspace.index',side_effect=AssertionError):
            self.assertIn('empty',self.turn('Can you see notes.txt on the file system?'))
            self.file.write_text('violet\n')
            self.assertIn('violet',self.turn('how about now?'))
            self.file.write_text('orange\n')
            self.assertIn('orange',self.turn('Check it again'))
            self.file.unlink()
            self.assertIn('couldn’t read',self.turn('Is it still there?'))

    def test_side_chat_and_legacy_history(self):
        self.file.write_text('updated')
        self.req['main_history']=[dict(user='Read notes.txt',assistant='empty')]
        self.assertIn('updated',self.turn('refresh',operation='side'))

    def test_bare_name_can_be_ambiguous(self):
        for parent in ('one','two'):
            (self.root/parent).mkdir()
            (self.root/parent/'main.py').touch()
        self.assertEqual(self.turn('Can you see main.py?').splitlines(),
                         ['Which path should I check?', '', 'one/main.py', 'two/main.py'])

    def test_ignore_assistant_invented_path(self):
        self.req['history']=[dict(user='hello',assistant='inspect notes.txt')]
        self.assertEqual([],inspection.recent_paths(self.req))

    def test_read_replaces_search_body(self):
        self.file.write_text('current')
        idx=Mock()
        idx.search.return_value=[dict(path='notes.txt',start=1,text='stale')]
        self.req['instruction']='Where is the module defined?'
        with patch('workspace.index',return_value=idx):
            _,hits=inspection.inspect(self.req,lambda *_:'SEARCH',Mock())
        self.assertEqual(hits[0]['text'],'current')

    def test_block_and_other_topics(self):
        self.req['history']=[dict(user='Check notes.txt',assistant='empty')]
        with patch('workspace.read',side_effect=AssertionError):
            for text in ('Tell me a joke','What time is it now?', 'Do not read notes.txt'):
                self.req['instruction']=text
                self.assertEqual(inspection.inspect(self.req,lambda *_:'CHAT',Mock()),(None,[]))

    def test_symlink_not_read(self):
        (self.root/'other.txt').symlink_to(self.file)
        self.assertIn('couldn’t read',self.turn('Can you see other.txt?'))

    def test_dynamic_recheck_uses_tool_reference(self):
        self.req.update(instruction='Walk me through the contents',history=[
            dict(user='Which module handles this?',assistant='Old answer',source_paths=['notes.txt'])])
        self.file.write_text('revised')
        choose=Mock(return_value='READ')
        _,hits=inspection.inspect(self.req,choose,Mock())
        choose.assert_called_once_with(self.req['instruction'],['notes.txt'])
        self.assertEqual(hits[0]['text'],'revised')

    def test_recreate_and_same_length_updates(self):
        for value in ('blue','gold','pink'):
            self.file.write_text(value)
            prompt='Read notes.txt' if not self.req['history'] else 'How about now?'
            self.assertIn(value,self.turn(prompt))
        self.file.unlink()
        self.assertIn('couldn’t read',self.turn('Check again'))
        self.file.write_text('jade')
        self.assertIn('jade',self.turn('And now?'))

    def test_refresh_chain_ends_at_new_topic_or_rejected_turn(self):
        first=dict(user='Read notes.txt',source_paths=['notes.txt'])
        for boundary in (dict(user='Tell me a joke'),dict(first,outcome='needs-work')):
            self.req['history']=[first,boundary,dict(user='And now?')]
            self.assertEqual([],inspection.recent_paths(self.req))

    def test_recheck_never_substitutes_same_basename(self):
        self.turn('Read notes.txt')
        folder=self.root/'elsewhere'
        folder.mkdir()
        self.file.rename(folder/self.file.name)
        self.assertIn('couldn’t read',self.turn('And now?'))

    def test_invalid_or_oversize_reads_do_not_reuse_old_contents(self):
        self.req.update(instruction='How about now?',history=[
            dict(user='Check notes.txt',assistant='old contents',source_paths=['notes.txt'])])
        for payload in (b'abc\x00',b'\xff',b'x'*50001):
            with self.subTest(size=len(payload)):
                self.file.write_bytes(payload)
                direct,hits=inspection.inspect(self.req,lambda *_:"READ",Mock())
                self.assertEqual([],hits)
                self.assertIn('couldn’t read',direct['answer'])

    def test_tool_selector_cannot_run_arbitrary_commands(self):
        self.req.update(instruction='What is the project status?')
        with patch('workspace.tools') as tools:
            for choice in ('STATUS','DIFF','FILES','LOG'):
                inspection.inspect(self.req,lambda *_:choice,Mock())
                tools.assert_called_once_with(self.root,'/'+choice.lower())
                tools.reset_mock()
            inspection.inspect(self.req,lambda *_:'bash echo unexpected',Mock())
            tools.assert_not_called()

    def test_git_rechecks_live_and_switches(self):
        import subprocess
        subprocess.run(['git','init','-q',self.root],check=True)
        initial=engine.handle(dict(self.req,instruction='/status'))
        self.assertEqual(initial['observation'],'STATUS')
        self.req['history']=[dict(user='/status',assistant=initial['answer'],observation='STATUS')]
        self.file.write_text('fresh git data')
        subprocess.run(['git','-C',self.root,'add','notes.txt'],check=True)
        for choice,expected in [('STATUS','A  notes.txt'),('DIFF','+fresh git data'),('LOG','no commits')]:
            with patch('engine.workspace_choice',return_value=choice) as selector:
                reply=engine.handle(dict(self.req,instruction='Could you corroborate that?'))
                self.assertIn(expected,reply['answer'])
                self.assertEqual(selector.call_args.args[-1],'STATUS')
                self.assertEqual(reply['observation'],choice)

    def test_panes_request_latest_snapshot_without_actions(self):
        import io,json
        for tool in ('BROWSER','TERMINAL'):
            req=dict(self.req,root='',snapshot_bridge=True,network_allowed=True,
                     permissions='Auto',_interactive=True,instruction='Was that resolved?',
                     history=[dict(user='Earlier task',assistant='stale',observation=tool)])
            for data in ('latest','updated',''):
                stream=io.StringIO()
                with patch('engine.workspace_choice',return_value=tool),patch('sys.__stdout__',stream),patch(
                        'sys.stdin',io.StringIO(json.dumps(dict(snapshot=data))+'\n')):
                    result=engine.handle(dict(req))
                self.assertIn(data or 'No current',result['answer'])
                self.assertNotIn('stale',result['answer'])
                self.assertEqual(result['observation'],tool)
                self.assertEqual([json.loads(l) for l in stream.getvalue().splitlines() if 'observe' in l],[dict(observe=tool)])

    def test_denied_snapshot_does_not_open_pipe(self):
        for tool in ('BROWSER','TERMINAL'):
            with patch('sys.stdin.readline',side_effect=AssertionError):
                result=inspection.snapshot(dict(self.req,snapshot_bridge=True,_interactive=True),tool,Mock())
                self.assertIn('permissions',result['answer'])
        result=inspection.snapshot(dict(self.req,snapshot_bridge=True,_interactive=True,
            permissions='Auto',network_allowed=False),'BROWSER',Mock())
        self.assertIn('permissions',result['answer'])

class InspectionScope(unittest.TestCase):
    def test_quantity_in_unbound_chat(self):
        choose=Mock(return_value='LOG')
        req=dict(root='',instruction='A branch has 25 units and returns 4. How many remain?')
        self.assertEqual(inspection.inspect(req,choose,None),(None,[]))
        choose.assert_not_called()
        req.update(instruction='How many commits on the git branch in 2 days?')
        self.assertIn('workspace',inspection.inspect(req,choose,None)[0]['answer'])
