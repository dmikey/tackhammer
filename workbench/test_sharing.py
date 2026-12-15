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
