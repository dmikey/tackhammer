import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import specialist_releases as packs


class Releases(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.cache=self.root/'cache'
        self.app=self.root/'runtime'
        self.file=packs.folder(self.app,'chat')
        self.file.mkdir(parents=True)
        (self.app/packs.INDEX).write_text('["chat"]')
        (self.file/packs.FILES[0]).write_text('{"lora_parameters":{"rank":4}}')
        self.stage(1)

    def stage(self,version,shape=1):
        header=json.dumps({'test':{'shape':[shape],'dtype':'U8','data_offsets':[0,shape]}}).encode()
        (self.file/packs.FILES[1]).write_bytes(len(header).to_bytes(8,'little')+header+bytes([version])*shape)
        packs.seal(self.app)

    def sync(self,action='sync'):
        return packs.manage(self.app,action,self.cache)

    def test_upgrade_relaunch_rollback_reapply(self):
        first=self.sync()['active']
        self.stage(2)
        second=self.sync()['active']
        self.assertNotEqual(first,second)
        self.assertEqual(self.sync()['previous'],first)
        self.assertEqual(self.sync('rollback')['active'],first)
        self.assertFalse(self.sync()['automatic'])
        self.assertEqual(packs.selected_root(self.app,self.cache),self.cache/first)
        self.assertEqual(self.sync('apply')['active'],second)
        self.assertEqual(packs.selected_root(self.app,self.cache),self.app)

    def test_disabled_then_enabled(self):
        first=self.sync('disable')['active']
        self.stage(2)
        self.assertEqual(self.sync('check')['active'],first)
        self.assertNotEqual(self.sync('enable')['active'],first)

    def test_integrity(self):
        self.sync()
        state=self.cache/'selection.json'
        before=state.read_bytes()
        (self.file/packs.FILES[1]).write_bytes(b'broken')
        with self.assertRaises(ValueError):self.sync()
        self.assertEqual(before,state.read_bytes())

    def test_incompatible(self):
        self.sync()
        self.stage(2,2)
        self.assertIsNone(self.sync()['previous'])
        with self.assertRaises(ValueError):self.sync('rollback')

    def test_corrupted_backup(self):
        first=self.sync()['active']
        self.stage(2)
        self.sync()
        (packs.folder(self.cache/first,'chat')/packs.FILES[1]).write_bytes(b'broken')
        with self.assertRaises(ValueError):self.sync('rollback')
        self.assertEqual(packs.selected_root(self.app,self.cache),self.app)

    def test_duplicate_or_invalid_keys(self):
        for ids in [['chat','chat'],['../other']]:
            (self.app/packs.INDEX).write_text(json.dumps(ids))
            with self.assertRaises(ValueError):self.sync()
