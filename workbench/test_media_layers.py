import json
from pathlib import Path
import tempfile
import unittest
from media_layers import resolve,BASES
from adapter_bundle import digest
from engine import verified_file


class Compositions(unittest.TestCase):
    def test_all_bases_integrity_and_review(self):
        for key,base in BASES.items():
            with self.subTest(base=base), tempfile.TemporaryDirectory() as folder:
                home=Path(folder)
                checkpoint=home/base/'model.safetensors'
                checkpoint.parent.mkdir(parents=True)
                checkpoint.write_bytes(key.encode())
                directory=home/'media-layers'/key
                result=dict(recipe='blend',correct=3,baseline=2,regressions=0)
                record=dict(base_sha256=digest(checkpoint),reviewed={'audio':result})
                for kind in ('voice','media'):
                    dest=directory/kind
                    dest.mkdir(parents=True)
                    record[kind]={}
                    for file in ('adapter_config.json','adapters.safetensors'):
                        (dest/file).write_bytes(kind.encode())
                        record[kind][file]=digest(dest/file)
                def read():
                    (directory/'review.json').write_text(json.dumps(record))
                    return resolve(home,key in ('lite','medium'),key in ('medium','heavy'),['audio'],verified_file)
                self.assertEqual([p[1] for p in read()[1]],[.75,.25])
                result['regressions']=1
                self.assertIsNone(read())
                result['regressions']=0
                result['baseline']=3
                self.assertIsNone(read())
                result['baseline']=2
                (directory/'voice/adapter_config.json').write_bytes(b'stale')
                with self.assertRaises(ValueError):
                    read()
                checkpoint.write_bytes(b'different')
                with self.assertRaises(ValueError):
                    read()
