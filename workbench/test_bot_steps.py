import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import bot_agent
import bot_steps


class AdaptiveTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.target=self.root/'notes.txt'
        self.target.write_text('before')
        self.req=dict(operation='botRun',root=str(self.root),permissions='Bot read only',
                      network_allowed=False,bot_internet=False,bot_adaptive=True,
                      bot_plan=dict(name='Editor',tools=['bash','edit'],task='Improve notes.',skills=[]),
                      bot_inputs={'edit':'notes.txt'},instruction='Improve notes.')
        self.edit=dict(action='edit',path='notes.txt',old='before',new='after')
        self.finish=dict(action='finish',summary='Checked the changes.')
        self.shell=dict(action='bash',command='cat notes.txt')
        gate=patch('bot_steps.authorize')
        self.gate=gate.start()
        self.addCleanup(gate.stop)

    def run_steps(self,*actions):
        self.model=Mock(side_effect=[json.dumps(a) for a in actions])
        return bot_agent.handle(self.req,self.model,lambda _:None)

    def test_clarification_stops_before_edit(self):
        result=self.run_steps(dict(action='ask',question='Which section should change?'),self.edit)
        self.assertEqual(result['response_state'],'needs_input')
        self.assertEqual(result['answer'],'Which section should change?')
        self.assertEqual(result['bot_receipt'],[])
        self.assertEqual(self.target.read_text(),'before')
        self.gate.assert_called_once_with('edit')  # snapshot permission, no write

    def test_action_feedback_and_isolation(self):
        with patch('guest_check.check',side_effect=[dict(answer='Exit 0\nbefore'),dict(answer='Exit 0\nafter')]) as vm:
            result=self.run_steps(self.shell,self.edit,self.shell,self.finish)
        self.assertEqual(result['bot_receipt'],['Bash · Exit 0','Saved and reread notes.txt','Bash · Exit 0'])
        self.assertEqual(self.target.read_text(),'after')
        for c in vm.call_args_list:
            self.assertEqual(c.kwargs,dict(bash=True,shared=str(self.root),network=False))
        self.assertIn('after',self.model.call_args.args[1])
        self.assertEqual(self.gate.call_count,4)

    def test_unrelated_check_cannot_clear_failure(self):
        with patch('guest_check.check',side_effect=[dict(answer='Exit 1\nTypeError'),dict(answer='Exit 0\nok')]):
            result=self.run_steps(self.shell,self.edit,dict(self.shell,command='pwd'),self.finish)
        self.assertIn('failed check',result['error'])

    def test_same_check_clears_after_edit(self):
        with patch('guest_check.check',side_effect=[dict(answer='Exit 1\nTypeError'),dict(answer='Exit 0\nok')]):
            result=self.run_steps(self.shell,self.edit,self.shell,self.finish)
        self.assertEqual(result['answer'],self.finish['summary'])

    def test_wrong_path_and_repeat_cannot_write(self):
        other=self.root/'other.txt'
        other.write_text('before')
        self.run_steps(dict(self.edit,path='other.txt'),self.edit,dict(self.edit,old='after',new='twice'),self.finish)
        self.assertEqual(other.read_text(),'before')
        self.assertEqual(self.target.read_text(),'after')

    def test_revocation_just_before_write(self):
        self.gate.side_effect=[None,PermissionError('Revoked')]
        result=self.run_steps(self.edit)
        self.assertIn('Revoked',result['error'])
        self.assertEqual(self.target.read_text(),'before')
        self.assertEqual(list(self.root.iterdir()),[self.target])

    def test_stale_files_and_links(self):
        with bot_steps.directory(self.root,self.target.name) as args:
            original=bot_steps.snapshot(*args)
        self.target.write_text('user change')
        with self.assertRaises(PermissionError):
            bot_steps.replace(self.root,self.target.name,original,'before','after')
        link=self.root/'link.txt'
        link.symlink_to(self.target)
        with self.assertRaises(OSError):
            bot_steps.replace(self.root,link.name,original,'before','after')
        self.assertEqual(self.target.read_text(),'user change')
        for path in ('../notes.txt','/tmp/a.txt','.git/config.txt'):
            with self.assertRaises(ValueError):
                with bot_steps.directory(self.root,path):pass

    def test_no_chat_execution(self):
        with patch('guest_check.check') as vm:
            self.req['bot_chat']=True
            self.run_steps(self.edit)
            vm.assert_not_called()
            self.gate.assert_not_called()
            self.assertEqual(self.target.read_text(),'before')

    def test_select_only_needed_connected_tool(self):
        self.req['bot_plan']['tools']=[]
        self.req.update(bot_bindings=[dict(provider='A',name='list'),dict(provider='B',name='count')])
        with patch('agent_mcp.exchange',return_value=dict(failed=False,output='7')) as send:
            with self.assertRaises(PermissionError):self.run_steps(dict(action='call1'))
            self.req['bot_internet']=True
            self.run_steps(dict(action='call1'),dict(action='call1'),self.finish)
            send.assert_called_once_with(1,kind='bot',slot=1)
