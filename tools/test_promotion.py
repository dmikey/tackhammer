import json
from pathlib import Path
import tempfile
import unittest
from promote_specialists import wins,reserve,ACTIONS


class Promotion(unittest.TestCase):
    def test_two_strict_wins(self):
        r=dict(id='a',expected='log',base='read',previous='status',candidate='log')
        self.assertTrue(wins([r]))
        self.assertFalse(wins([]))
        for key in ['previous','base']:
            self.assertFalse(wins([{**r,key:'log'}]))
        self.assertFalse(wins([r,dict(r,candidate='other')]))
        self.assertFalse(wins([r,r,dict(r,previous='log',candidate='bash')]))

    def test_holdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            tasks=d/'cases'
            data=d/'train'
            tasks.write_text('\n'.join(f'{k}|{k} example {i}' for k in ACTIONS for i in range(6)))
            data.write_text(json.dumps(dict(messages=[dict(role='user',content='header\nLOG EXAMPLE 4')])))
            with self.assertRaises(ValueError):reserve(tasks,[data],d/'ledger')
            data.write_text(json.dumps(dict(messages=[dict(role='user',content='separate')])))
            self.assertEqual(54,len(reserve(tasks,[data],d/'ledger')))
            with self.assertRaises(FileExistsError):reserve(tasks,[data],d/'ledger')

    def test_regressions(self):
        gain=dict(id='1',expected='status',previous='log',candidate='status',base='log')
        for change in (dict(candidate='web',previous='files'),dict(expected='chat',previous='chat'),dict(choices=['chat'])):
            self.assertFalse(wins([gain,dict(gain,id='2'),dict(gain,id='3',**change)]))
