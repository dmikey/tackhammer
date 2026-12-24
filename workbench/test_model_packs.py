import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import model_packs as packs


class ModelPacks(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.key='model-q35/2B'
        self.content=bytes(range(21))
        self.name='weights.safetensors'
        path=self.home/self.name
        path.write_bytes(self.content)
        overrides=patch.multiple(packs,CACHE=self.home/'cache',ORDER=(self.key,),CHUNK=8)
        overrides.start()
        self.addCleanup(overrides.stop)
        spec={'version':'v1','files':{self.name:packs.describe(path)},'remote':'https://example.invalid/'}
        (self.home/packs.INDEX).write_text(json.dumps({self.key:spec}))
        self.target=packs.location(self.home,self.key)
        self.stage=self.target.with_name('2B.partial')
        self.progress=[]
        self.calls=[]

    def read(self,url,offset,size):
        self.calls.append((offset,size))
        return self.content[offset:offset+size]

    def install(self,read):
        packs.install(self.home,lambda k,d,t:self.progress.append((d,t)),read)

    def test_resume_only_bad_chunks_then_offline(self):
        self.stage.mkdir(parents=True)
        (self.stage/self.name).write_bytes(self.content[:8]+b'x'*8+self.content[16:])
        with self.assertRaisesRegex(ValueError,'chunk'):
            self.install(lambda *args:b'x'*8)
        self.assertFalse(self.target.exists())
        self.install(self.read)
        self.assertEqual(self.calls,[(8,8)])
        self.assertEqual((self.target/self.name).read_bytes(),self.content)
        self.assertEqual(self.progress[-1],(21,21))
        self.install(lambda *args:self.fail('already installed'))
        (self.target/self.name).write_bytes(b'x'*21)
        with self.assertRaisesRegex(ValueError,'Cached'):
            self.install(self.read)

    def test_cache_link_cannot_redirect_writes(self):
        self.stage.mkdir(parents=True)
        (self.stage/self.name).symlink_to(self.home/self.name)
        with self.assertRaises(ValueError):
            self.install(self.read)
        self.assertFalse(self.calls)
        self.assertEqual((self.home/self.name).read_bytes(),self.content)

    def test_embedded_runtime(self):
        self.assertEqual(packs.location(self.home/'full',self.key),self.home/'full'/self.key)
