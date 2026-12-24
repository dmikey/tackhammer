import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import lite300 as api
import rolling_grades as rolling


class RollingTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.folder = self.out/'live'
        self.path = self.out/'predictions'/'example.json'
        api.freeze(self.folder/'run.json', {'run':'abc'})
        value = {'id':'example','patch':'change','run':'abc'}
        api.freeze(self.path, dict(value=value,digest=hashlib.sha256(api.encode(value)).hexdigest()))
        self.digest, _ = rolling.validate_prediction(api,self.path,'example','abc')
        self.result = dict(base={'baseline':True},receipt={'resolved':True,'status':0},seconds=1)

    def commit(self):
        rolling.commit(api,self.folder,'example',self.path,self.digest,self.result)

    def read(self, run='abc', key=None):
        return rolling.staged(self.folder,'example',run,key or self.digest)

    def test_no_publication_and_no_overwrite(self):
        self.assertIsNone(self.read())
        self.commit()
        self.assertEqual(self.read()['receipt'], self.result['receipt'])
        self.assertFalse((self.out/'grades').exists())
        self.assertFalse((self.out/'sealed.json').exists())
        self.result['seconds'] = 2
        with self.assertRaises(ValueError):
            self.commit()

    def test_invalidated_during_vm(self):
        self.path.write_text('changed')
        with self.assertRaises(ValueError):
            self.commit()
        self.assertIsNone(self.read())

    def test_cross_run_or_changed_receipt(self):
        self.commit()
        with self.assertRaises(ValueError):
            self.read('def')
        with self.assertRaises(ValueError):
            self.read(key='other')
        path = self.folder/self.path.name
        path.write_bytes(path.read_bytes().replace(b'true',b'false'))
        with self.assertRaises(ValueError):
            self.read()

    def test_infrastructure_error_retried(self):
        self.result['receipt'] = {'error':'VM offline'}
        self.commit()
        self.assertIsNone(self.read())

    def test_partial_stream_resumes_without_regrading(self):
        from unittest.mock import Mock
        from types import SimpleNamespace
        out = self.out/'partial'
        ids = ['missing','empty','submitted']
        run = 'abc'
        db = {key:key for key in ids}
        for key, patch in [('empty',''),('submitted','fix')]:
            value = dict(id=key,run=run,patch=patch)
            api.freeze(out/'predictions'/(key+'.json'),dict(value=value,
                       digest=hashlib.sha256(api.encode(value)).hexdigest()))
        check = Mock(side_effect=[{'baseline':True},{'resolved':True,'status':0},{'baseline':True}])
        class AllFiles:
            def __getitem__(self, key):
                return 'fp'
        fake = SimpleNamespace(sha=lambda path:'fp',encode=api.encode,freeze=api.freeze,
                               read=api.read,load_prediction=api.load_prediction,
                               check=check,outcome=api.outcome)
        live = out/'live'
        def step():
            rolling._grade(fake,out,False,1,lambda:False,
                           dict(files=AllFiles(),archives=AllFiles()),run,out/'data',db,ids,live)
        step()
        self.assertEqual(check.call_count,2)
        self.assertEqual(rolling.staged(live,'submitted',run,'fp')['receipt']['status'],0)
        step()
        step()
        self.assertEqual(check.call_count,3)
        self.assertFalse((live/'missing.json').exists())
        self.assertFalse((out/'grades').exists())
