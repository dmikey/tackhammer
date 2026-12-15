import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import guest_profiles as profiles


class ProfileTests(unittest.TestCase):
    def test_all_profiles_pinned(self):
        for project in profiles.profiles:
            for url, filename, digest in profiles.packages(project):
                self.assertTrue(url.startswith('https://'))
                self.assertEqual(Path(filename).name,filename)
                self.assertRegex(digest,r'^[0-9a-f]{64}$')

    def test_invalid_cache_fails_before_extraction(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(profiles,'CACHE',Path(folder)):
            url,filename,digest=profiles.packages('django')[0]
            (Path(folder)/filename).write_bytes(b'corrupted')
            with self.assertRaises(ValueError):
                profiles.layer('django',Path(folder)/'test.gz')

class SealedTests(unittest.TestCase):
    def test_regrade_refuses_tampering(self):
        import json
        from regrade import read_sealed, digest, LOCK
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            ids=list(json.loads(LOCK.read_text()))
            frozen=dict(cases=ids, hashes={'evidence/unseen-12.json':digest(LOCK)})
            (folder/'arm-freeze.json').write_text(json.dumps(frozen))
            path=folder/'arm-predictions.jsonl'
            path.write_text(''.join(json.dumps(dict(instance_id=k,model_patch=''))+'\n' for k in ids))
            (folder/'arm-predictions.sha256').write_text(digest(path))
            self.assertEqual(list(read_sealed(folder,'arm')[1]),ids)
            path.write_text(path.read_text()+'\n')
            with self.assertRaisesRegex(ValueError,'digest'):
                read_sealed(folder,'arm')

class LayerCacheTests(unittest.TestCase):
    def test_sealed_prefix_hit_and_rebuild(self):
        import harness
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)/'private'
            runtime = Path(tmp)/'runtime'
            runtime.write_bytes(b'first')
            def build(runtime,out,project):
                out.write_bytes(runtime.read_bytes())
            with patch.object(harness,'compact_runtime',side_effect=build) as make, patch.object(profiles,'layer'):
                def load():
                    return harness.persistent_layer('django',runtime,cache)
                image=load()
                self.assertEqual(load(),image)
                self.assertEqual(make.call_count,1)
                image.write_bytes(b'bad')
                self.assertEqual(load().read_bytes(),b'first')
                runtime.write_bytes(b'second')
                self.assertNotEqual(load(),image)
                self.assertEqual(make.call_count,3)
