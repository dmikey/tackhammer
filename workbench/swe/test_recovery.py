import unittest,tempfile
from unittest.mock import patch
from pathlib import Path
from recovery import coordinated_sources,statement
from issue_feedback import check_joint

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        for name in ('left','right'):
            (self.root/(name+'.py')).write_text('def normalize(x):\n    return x-1\n')
        self.issue='Fix both left.normalize() and right.normalize() to increase the value.'
    def test_cross_module(self):
        import agent_replay
        from harness import apply
        with patch('swe_agent.MediumPolicy.__call__',return_value='2|return x+1'):
            diff,meta=agent_replay.propose(self.root,self.issue,None,None,medium=True)
        self.assertEqual(meta['files'],['left.py','right.py'])
        self.assertEqual(diff.count('+++ b/'),2)
        apply(self.root,diff)
        for name in meta['files']:self.assertIn('x+1',(self.root/name).read_text())
    def test_ambiguous_symbol(self):
        self.assertFalse(coordinated_sources(self.root,'Fix both normalize() and right.normalize().'))
        self.assertFalse(coordinated_sources(self.root,'Fix left.normalize() then inspect right.normalize().'))
        (self.root/'other.py').symlink_to(self.root/'left.py')
        self.assertFalse(coordinated_sources(self.root,'Fix both other.normalize() and right.normalize().'))
    def test_restore_even_on_vm_error(self):
        task='\n'+'\x60'*3+'python\nimport left\nassert left.normalize(1)==2\n'+'\x60'*3
        changes={'left.py':'x=1','right.py':'x=2'}
        original={p:(self.root/p).read_bytes() for p in changes}
        def probe(root,code):
            if (root/'left.py').read_text()!='x=1':return 'assertion failed'
            self.assertEqual((root/'right.py').read_text(),'x=2')
            raise RuntimeError('test failure')
        with self.assertRaises(RuntimeError):check_joint(self.root,task,changes,probe)
        self.assertEqual(original,{p:(self.root/p).read_bytes() for p in changes})
    def test_role_selects_statement(self):
        code='def adjust(x):\n    state.value = x\n    if x is None:\n        raise ValueError()\n    return x\n'
        self.assertEqual(statement(code,'Update the cache','a.py',1,5,'state'),2)
        self.assertEqual(statement(code,'Inspect failure','a.py',1,5,'failure'),3)
        self.assertEqual(statement(code,'Lookup definition','a.py',1,5,'definition'),5)
    def test_bounded_edit(self):
        from recovery import block_action
        lines=['def f(v):\n','    return v\n']
        self.assertEqual(block_action('EDIT 2 2\nif v is None:\n    return 0\nreturn v',lines,{2}),
                         'EDIT 2 2\n    if v is None:\n        return 0\n    return v')
        for bad in ['EDIT 1 2\npass','EDIT 2 3\npass','EDIT 2 1\npass','EDIT 2 2\n'+'pass\n'*13]:
            self.assertIsNone(block_action(bad,lines,{2}))
    def test_exact_excerpt(self):
        from recovery import excerpt_edit
        lines=['    return count\n']*2
        answer='BEFORE\nreturn count\nAFTER\nreturn count + 1'
        self.assertIsNone(excerpt_edit(answer,lines,{1,2}))
        self.assertEqual(excerpt_edit(answer,lines,{2}),'EDIT 2 2\n    return count + 1')
    def test_dead_code(self):
        from recovery import validate_change
        source='def run():\n    return 1\n'
        with self.assertRaises(ValueError):validate_change(source,source+'    return 2\n')
        with self.assertRaises(ValueError):validate_change(source,source.replace('return','"doc"\n    return'))
        validate_change(source,source.replace('1','2'))
    def test_follow_direct_link_only(self):
        from recovery import related_site
        code='def normalize(x):\n    return x\ndef render(item):\n    return normalize(item)\n'
        self.assertEqual(related_site(code,2,'normalize ignores format'),(4,'caller'))
        self.assertEqual(related_site(code,4,'normalize ignores format'),(1,'callee'))
        self.assertIsNone(related_site(code,2,'unrelated exception'))
        self.assertIsNone(related_site(code+'def another(x): return normalize(x)\n',2,'normalize fails'))
    def test_multiline_and_long_region(self):
        code='def build():\n    result = (\n        1 + 2\n    )\n'
        self.assertEqual(statement(code,'result is wrong','a.py',1,4,'definition'),2)
        code='class Store:\n    """'+('help\n'*80)+'"""\n    def write(self):\n        self.total = 1\n'
        self.assertEqual(statement(code,'total fails to update','a.py',1,90,'state'),84)
    def test_skip_documentation(self):
        docs='    """'+'details\n'*110+'"""\n'
        code='def compute():\n'+docs+'    return x\n'
        self.assertEqual(statement(code,'wrong calculation','a.py',1,113,'definition'),113)
        code='class Example:\n'+docs+'    def run(self):\n        return x\n'
        self.assertEqual(statement(code,'wrong calculation','a.py',1,50,'definition'),114)

class ProductionRecoveryTests(unittest.TestCase):
    def test_retry_bounds(self):
        from recovery import retry
        with patch('recovery.recover') as recover,patch('recovery.block_retry') as block:
            for status,n in [('Cancelled',1),('Stalled',6),('Submitted',2)]:
                retry('a.py','','',1,3,None,dict(status=status,attempts=n))
            recover.assert_not_called()
            block.assert_not_called()
            recover.return_value=None
            retry('a.py','','',1,3,None,dict(status='Stalled',attempts=3,failure='Tests failed.'))
            block.assert_called_once()

    def test_project_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for name in ('encode','decode'):
                (root/(name+'.py')).write_text(f'def {name}(x): return x\n')
            issue='Repair paired encode() and decode() for nested values'
            self.assertEqual(coordinated_sources(root,issue),{'encode.py':1,'decode.py':1})
            self.assertFalse(coordinated_sources(root,issue,[root/'decode.py']))

    def test_parameter_collision(self):
        from harness import match_parameter_ids
        label='file.py::test_value[a'
        expected=[label]
        results={label+' b]':'failed'}
        self.assertEqual(match_parameter_ids(results,expected)[label],'failed')
        results[label+' c]']='passed'
        self.assertNotIn(label,match_parameter_ids(results,expected))

    def test_joint_retries_require_new_evidence(self):
        import agent_replay
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for name in ('left','right'):
                (root/(name+'.py')).write_text('def normalize(x):\n    return x-1\n')
            for outcomes,success in [(['assertion failed','passed'],True),(['unavailable'],False)]:
                with patch('swe_agent.MediumPolicy.__call__',side_effect=['2|return x+1']*2+['2|return x+2']*2), \
                     patch('issue_feedback.check_joint',side_effect=[['assertion failed']*2,outcomes]) as check:
                    diff,meta=agent_replay.propose(root,'Fix both left.normalize() and right.normalize() to increase the value.',None,None,medium=True)
                    self.assertEqual(check.call_count,2)
                    self.assertEqual(bool(diff),success)
                    self.assertTrue(meta['joint_retry'])
                    if success:self.assertEqual(diff.count('return x+2'),2)
