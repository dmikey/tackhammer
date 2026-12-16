import unittest
from guest_check import check, share_files
from terminal_session import launch
from pathlib import Path


class Sharing(unittest.TestCase):
    def test_network_and_project_combinations_fail_closed(self):
        with self.assertRaises(ValueError):
            check(b'pwd','',bash=True,network=True,shared='/tmp')
        with self.assertRaises(ValueError):
            check(b'pwd','',shared='/tmp')
        for project, online in [('',True),('/project',False)]:
            with self.assertRaises(ValueError):
                launch('',project,online,'/tmp')

    def test_reject_broad_shares(self):
        for path in ['/',str(Path.home()),'.']:
            with self.assertRaises(ValueError):
                share_files(path)

    def test_live_workspace_requires_approval_and_offline_isolation(self):
        for approval in (None,'Preview only','Ask first'):
            with self.assertRaises(ValueError):
                launch('','',False,workspace='/project',approval=approval)
        for extra in (dict(network=True,bash=True),dict(bash=False),dict(bash=True,shared='/other')):
            with self.assertRaises(ValueError):
                check(b'pwd','',workspace='/project',**extra)
        for project,online,share in [('',True,None),('/other',False,None),('',False,'/other')]:
            with self.assertRaises(ValueError):
                launch('',project,online,share,workspace='/project',approval='Auto')

    def test_reject_unapproved_workspace_command(self):
        from unittest.mock import patch
        import engine
        with patch('guest_check.check') as run:
            for permission,approved,online in [('Preview only',True,False),('Ask first',False,False),
                                                ('Auto',True,True),('unknown',True,False)]:
                result=engine.handle(dict(operation='bash',root='/project',instruction='pwd',
                    live_workspace=True,permissions=permission,online_approved=approved,network_allowed=online))
                self.assertIn('error',result)
            run.assert_not_called()

    def test_guest_shell_is_allowlisted(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from guest_shell import login_shell,console
        for path,expected in [('/bin/zsh','zsh'),('/bin/bash','bash'),('/bin/sh','sh'),
                              ('/usr/local/bin/fish','bash'),('/bin/zsh; true','bash')]:
            with patch('guest_shell.pwd.getpwuid',return_value=SimpleNamespace(pw_shell=path)):
                self.assertEqual(login_shell(),expected)
                self.assertIn(b'setsid /bin/'+expected.encode()+b' ',console(expected))
