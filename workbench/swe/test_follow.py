import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import follow
import lite300 as lite


class FollowTest(unittest.TestCase):
    def test_locks_before_grading_and_detects_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data = folder/'data'
            data.mkdir()
            ids = ['alpha__test-1','beta__test-2']
            db = {key:dict(instance_id=key) for key in ids}
            (data/'runtime2.tar').write_bytes(b'guest')
            for key in ids:
                (data/(key+'.tgz')).write_bytes(b'archive')
            lite.freeze(folder/'manifest.json',dict(ids=ids,
                archives={k:lite.sha(data/(k+'.tgz')) for k in ids},
                dataset=follow.hashlib.sha256(lite.encode(db)).hexdigest()))
            def write(key,change):
                value=dict(id=key,run=lite.sha(folder/'manifest.json'),patch=change)
                lite.freeze(folder/'predictions'/(key+'.json'),dict(value=value,
                    digest=follow.hashlib.sha256(lite.encode(value)).hexdigest()))
            write(ids[0],'diff')
            write(ids[1],'')
            calls=[]
            def check(row,change):
                self.assertTrue((folder/'locks'/(row['instance_id']+'.json')).exists())
                calls.append(change)
                return {'baseline':False}
            with patch.object(lite.unseen,'rows',return_value=db), patch.object(lite,'check',check), \
                 patch.object(lite.harness,'DATA',data), patch.object(lite.unseen,'DATA',data), \
                 patch.object(lite.cohort,'DATA',data):
                follow.follow(folder)
                follow.follow(folder)
                self.assertEqual(calls,[''])
                self.assertEqual(set(lite.read(folder/'sealed.json')),set(ids))
                (folder/'predictions'/(ids[0]+'.json')).unlink()
                write(ids[0],'different')
                with self.assertRaises(ValueError):
                    follow.follow(folder)
