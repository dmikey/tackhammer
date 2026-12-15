import tempfile
import unittest
from pathlib import Path

from repair_context import explicit_location, hunk, related_method, inherited_layout, repeated_site
from swe_agent import repair


class ContextTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_trace_relocates_and_rejects_ambiguous_names(self):
        src = 'def price():\n    return subtotal / count\n'
        task = 'File "/build/shop/cart.py", line 52, in price\n    return subtotal / count'
        for name in ('main','vendor'):
            folder = self.root/name/'shop'
            folder.mkdir(parents=True)
            (folder/'cart.py').write_text(src)
        self.assertIsNone(explicit_location(self.root,task))
        self.assertEqual(explicit_location(self.root,task.replace('build','main')),('main/shop/cart.py',1,2))
        (self.root/'link.py').symlink_to(self.root/'main/shop/cart.py')
        self.assertIsNone(explicit_location(self.root,task.replace('shop/cart','link')))

    def test_hunk_unique_context(self):
        source = 'def f(x):\n    return x-2\n# end\n'
        task = '--- a/math.py\n+++ b/math.py\n@@ -7,3 +7,3 @@\n def f(x):\n-    return x-2\n+    return x-1\n # end\n'
        self.assertEqual(hunk('math.py',source,task),source.replace('-2','-1'))
        self.assertIsNone(hunk('math.py',source*2,task))
        self.assertIsNone(hunk('math.py',source,task.replace('7,3','7,8')))
        self.assertIsNone(hunk('other.py',source,task))
        value,meta=repair('math.py',source,task,1,lambda s:s,policy=self.fail)
        self.assertEqual(value,source.replace('-2','-1'))
        self.assertEqual(meta['actions'],['READ','EDIT','CHECK'])

    def test_project_predicate_requires_matching_receiver_and_trace(self):
        src = ('def compare(self, sku, old_sku):\n    self.get_catalog().load()\n'
               '    if sku != old_sku:\n        raise LookupError()\n')
        issue = 'Fix equivalent SKU handling\nFile "orders.py", line 4, in compare\n    raise LookupError()'
        peer = self.root/'catalog.py'
        peer.write_text('class Catalog:\n    def equivalent_keys(self,sku1,sku2): return True\n')
        value = related_method(self.root,'orders.py',src,issue)
        self.assertIn('not self.get_catalog().equivalent_keys(sku, old_sku)',value)
        self.assertIsNone(related_method(self.root,'orders.py',src,issue.splitlines()[0]))
        peer.write_text(peer.read_text().replace('Catalog','Unknown'))
        self.assertIsNone(related_method(self.root,'orders.py',src,issue))

    def test_layout_requires_stateless_base_and_project_example(self):
        src = 'class Parent:\n    pass\nclass Frame(Parent):\n    __slots__ = ()\n'
        issue = 'Frame has __dict__ despite __slots__'
        path = self.root/'frame.py'
        path.write_text(src)
        name,text=inherited_layout(self.root,path.name,src,issue)
        self.assertEqual(name,path.name)
        self.assertEqual(text.count('__slots__'),2)
        for alt in [src.replace('pass','def __init__(self): self.x = 1'),src.replace('()','("x",)')]:
            path.write_text(alt)
            self.assertIsNone(inherited_layout(self.root,path.name,alt,issue))

    def test_parallel_checks_require_visible_identical_sites(self):
        src = 'def f(a,b):\n    if len(a)>max_size: return 1\n    if len(a)>max_size: return 1\n'
        pair = repeated_site(src,1,3,'fix max_size')
        self.assertEqual(pair,[2,3])
        candidate,_=repair('a.py',src,'fix max_size',2,lambda s:s,
                           policy=lambda _:'2|if len(a)>=max_size: return 1',parallel=pair)
        self.assertEqual(candidate.count('>=max_size'),2)

    def test_extract_specification_only_with_matching_bounds(self):
        from repair_context import specified_quantity
        line='if max(samples) >= lower_limit:'
        self.assertEqual(specified_quantity('lower_limit <= median_price(batch) < cap',line),'median price')
        self.assertIsNone(specified_quantity('limit < count <= upper',line))
        self.assertIsNone(specified_quantity('lower_limit < size < upper or lower_limit < weight < upper',line))

    def test_same_expression_in_unrelated_functions_is_not_a_pair(self):
        src = ('def a(xs):\n    if len(xs)>max_size: return True\n'
               'def b(xs):\n    if len(xs)>max_size: return True\n')
        self.assertEqual(repeated_site(src,1,4,'Fix max_size'),[])

    def test_inheritance_rejects_external_symlink(self):
        source = 'from helper import Helper\nclass Item(Helper):\n    __slots__ = ()\n'
        path = self.root/'item.py'
        path.write_text(source)
        with tempfile.TemporaryDirectory() as other:
            helper = Path(other)/'helper.py'
            helper.write_text('class Helper:\n    pass\n')
            (self.root/'helper.py').symlink_to(helper)
            self.assertIsNone(inherited_layout(self.root,path.name,source,'Item has __dict__ despite __slots__'))

    def test_scope_precondition_only_to_duplicate_return(self):
        from repair_context import narrow_guard
        src = """def pack(records, keys, valid):
    if len(records) == len(keys) == 1:
        return records[0]
    if valid:
        records = sorted(records)
    else:
        raise ValueError("invalid")
    if len(records) == 1:
        return records[0]
    return records
"""
        change = src.replace('if valid:', 'if valid and len(keys) == 1:')
        result = narrow_guard(src, change)
        namespace = {}
        exec(result, namespace)
        pack = namespace['pack']
        self.assertEqual(pack([2, 1], ['a','b'], True), [1, 2])
        self.assertEqual(pack([2], ['a'], True), 2)
        with self.assertRaises(ValueError):
            pack([2], ['a','b'], True)
        self.assertIsNone(narrow_guard(src, change.replace('valid and len(keys)', 'valid and len(records)')))
        self.assertIsNone(narrow_guard(src, src))

    def test_peer_validation_only_uses_project_predicates(self):
        from repair_context import peer_checks
        src = 'if any(broken(x) for x in files):\n    raise ValueError\n'
        peer = 'if left.readable is False or right.readable is False:\n    raise OSError\n'
        (self.root/'test_skip.py').write_text(peer)
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp)/'other.py'
            outside.write_text(peer)
            (self.root/'link.py').symlink_to(outside)
            self.assertIsNone(peer_checks(src, 2, self.root))
        (self.root/'io_rules.py').write_text(peer)
        self.assertEqual(peer_checks(src, 2, self.root)[2], ['if any(x.readable is False for x in files):'])
        self.assertIsNone(peer_checks(src, 1, self.root))

    def test_low_effort_fix_can_use_local_policy(self):
        from engineering import use_focused
        from unittest.mock import patch
        with patch('routing.route', return_value='4B local'):
            self.assertTrue(use_focused('example.py','def total(x): return x * x',
                                        'Fix wrong multiplication', {'mode':'0.6B local'}))
            self.assertFalse(use_focused('example.py','def total(x): return x * x',
                                         'Rewrite everything', {'mode':'0.6B local'}))

    def test_module_and_operation_filter(self):
        from repair_context import operator_sites, notation_sites
        folder = self.root/'lib'/'formatters'
        folder.mkdir(parents=True)
        code = 'def render_Add(x): return x\ndef convert_emph(y): return y\n'
        (folder/'html.py').write_text(code)
        (folder/'test_copy.py').write_text(code)
        self.assertEqual(operator_sites(self.root,'Fix a+b\nlib.formatters'),[('lib/formatters/html.py',1,1)])
        self.assertFalse(operator_sites(self.root,'Fix a-b\nlib.formatters'))
        self.assertEqual(notation_sites(self.root,'from lib.formatters import render\n\\emph{x}'),
                         [('lib/formatters/html.py',2,2)])
        self.assertFalse(notation_sites(self.root,'from ..lib.formatters import render\n\\emph{x}'))

    def test_infer_guard_only_with_existing_passthrough(self):
        from repair_context import tokenizer_guard, separating_test
        code = """import re
class Scanner:
    word = r'[a-zA-Z][a-zA-Z0-9]*'
    def compile_tokens(self):
        return re.compile(self.word)
    def scan(self, chunk):
        pattern = self.compile_tokens()
        return pattern.findall(chunk) if isinstance(chunk, str) else [chunk]
"""
        task = "Parser drops '東京'"
        self.assertIsNone(separating_test(['x'], ['1']))
        self.assertIsNone(tokenizer_guard(code.replace('[chunk]', '[]'),task))
        self.assertIsNone(tokenizer_guard(code,"Parsing 'abc'"))
        namespace = {}
        exec(tokenizer_guard(code,task),namespace)
        scan = namespace['Scanner']().scan
        self.assertEqual(scan('東京'),['東京'])
        self.assertEqual(scan('foo bar2'),['foo','bar2'])
        self.assertEqual(scan(4),[4])

    def test_focused_large_file_review(self):
        import engine
        file = self.root/'large.py'
        source = '# padding\n'*3000+'amount = 3\n'
        file.write_text(source)
        def edit(text,*_):
            return text.replace('amount = 3','amount = 4'),dict(tps=0,peak=0,ttft_ms=0),'test'
        with self.assertRaises(ValueError):
            engine.change(self.root,file.name,'','Automatic',model_call=edit)
        result = engine.change(self.root,file.name,'','Automatic',model_call=edit,focused=True)
        self.assertEqual(file.read_text(),source)
        request = dict(root=str(self.root),relative=file.name,source_hash=result['source_hash'],
                       instruction=result['candidate'],reviewed_patch=result['patch'])
        file.write_text(source+'# changed\n')
        with self.assertRaisesRegex(ValueError,'changed'):
            engine.apply_reviewed(request)
        file.write_text(source)
        engine.apply_reviewed(request)
        self.assertEqual(file.read_text(),result['candidate'])


class RecursionTests(unittest.TestCase):
    source = """class Engine:
    @classmethod
    def convert(cls, obj):
        if obj.disabled:
            return
        if obj.ready:
            pass
        if not obj.disabled:
            return step(obj)

def step(v):
    if v.ready:
        v = Engine.convert(v)
    return v

class Item:
    disabled = False
    ready = True
"""
    frames = [['demo.py','convert',9],['demo.py','step',13]] * 4

    def test_cycle_requires_repeated_dispatch_and_shared_predicate(self):
        from repair_context import cycle_edit
        path,line,updated = cycle_edit(self.frames,lambda _:self.source)
        self.assertEqual((path,line),('demo.py',9))
        self.assertIn('if obj.ready:\n                return\n',updated)
        compile(updated,path,'exec')
        self.assertIsNone(cycle_edit(self.frames[:4],lambda _:self.source))
        self.assertIsNone(cycle_edit(self.frames,lambda _:self.source.replace('v.ready','v.other')))

    def test_untrusted_trace_and_ambiguous_examples(self):
        from repair_context import cycle_edit, recursion_example
        self.assertIsNone(cycle_edit([['../escape.py','f',3]]*8,self.fail))
        self.assertIsNone(cycle_edit([None]*8,self.fail))
        example = 'RecursionError\n```python\nf()\n```'
        self.assertIsNone(recursion_example(example*2,['lib/__init__.py']))
        self.assertIsNone(recursion_example(example,['a/__init__.py','b/__init__.py']))
        self.assertEqual(recursion_example(example,['lib/__init__.py']),'from lib import f\nf()')

    def test_blind_action_reads_before_editing(self):
        from swe_agent import Workspace
        src = 'x = 1\n' * 60
        env = Workspace('sample.py',src,lambda result:result,lambda _:None)
        env.read(1)
        action = {'text':'60|x = 2'}
        status,feedback = env.execute(action)
        self.assertIsNone(status)
        self.assertIn('60|x = 1',feedback)
        self.assertIsNone(env.result)
        self.assertEqual(env.calls,['READ','READ'])
        self.assertEqual(env.execute(action)[0],'Stalled')
        self.assertIsNone(env.result)
        self.assertEqual(env.execute({'text':'60|x = 3'})[0],'Submitted')
        self.assertTrue(env.result.endswith('x = 3\n'))


class LookupTests(unittest.TestCase):
    def test_skip_unrelated_paths_without_hiding_ambiguous_sources(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root/'unrelated.py').write_text('pass\n')
            (root/'calc.py').write_text('def total(x):\n    return sum(x)\n')
            task = 'File "calc.py", line 2, in total\n    return sum(x)'
            resolve = Path.resolve
            def checked(path,*args,**kwargs):
                self.assertNotEqual(path.name,'unrelated.py')
                return resolve(path,*args,**kwargs)
            with patch.object(Path,'resolve',checked):
                self.assertEqual(explicit_location(root,task),('calc.py',1,2))
                (root/'nested').mkdir()
                (root/'nested/calc.py').write_text('pass\n')
                self.assertIsNone(explicit_location(root,task.replace("calc.py","/build/nested/calc.py")))


class RepairInferenceTests(unittest.TestCase):
    def test_separate_spans_get_one_validation(self):
        from swe_agent import Workspace
        before = 'first = 0\n' + '# padding\n'*90 + 'last = 0\n'
        after = before.replace('= 0','= 2')
        checks = []
        env = Workspace('example.py',before,checks.append,lambda _:None)
        _,action = env.prepare(after)
        self.assertTrue({1,92} <= env.visible)
        self.assertEqual(env.execute(dict(text=action))[0],'Submitted')
        self.assertEqual(checks,[after])
        fresh = Workspace('example.py',before,checks.append,lambda _:None)
        self.assertIsNone(fresh.execute(dict(text=action))[0])
        self.assertEqual(checks,[after])

    def test_empty_recursive_aggregation(self):
        from repair_context import empty_unpack
        src = """def collect(nodes):
    if isinstance(nodes, str):
        return [nodes], ()
    seen = []
    vals, sizes = zip(*(collect(child) for child in nodes))
    for group in vals:
        seen.extend(group)
    return seen, (len(vals),) + sizes[0]
"""
        report = 'Cannot unpack empty collection'
        updated = empty_unpack(src,5,report)
        scope = {}
        exec(updated,scope)
        self.assertEqual(scope['collect']([]),([], (0,)))
        self.assertEqual(scope['collect'](['a','b']),(['a','b'], (2,)))
        self.assertIsNone(empty_unpack(src.replace('collect(child)','external(child)'),5,report))
        self.assertIsNone(empty_unpack(src,5,'change the order'))

    def test_grouping_from_expected_text(self):
        from repair_context import grouping_operator,grouped_branch
        src = """def render(items):
    if len(items) == 1:
        return 'total' + '-' + items[0]
    else:
        return 'total' + '-(%s)' % '+'.join(items)
"""
        op = grouping_operator('Got `a-b-c`, expected `a-(b-c)`')
        self.assertEqual(op,'-')
        _,updated = grouped_branch(src,op)
        scope = {}
        exec(updated,scope)
        self.assertEqual(scope['render'](['b-c']),'total-(b-c)')
        self.assertEqual(scope['render'](['b']),'total-b')
        self.assertIsNone(grouping_operator('Got `a-b-c`, expected `a-(b-x)`'))
        self.assertIsNone(grouped_branch(src,'/'))

    def test_protocol_requires_related_read_write_paths(self):
        from repair_context import protocol_consistency
        src = """class Store:
    def validate(self, key):
        if isinstance(key, int):
            raise TypeError()
        return key

    def normalize(self, key):
        if isinstance(key, (int, str)):
            key = (key,)
        return key
"""
        child = """class Cache(Store):
    def __getitem__(self, k):
        k = self.normalize(k)
        return self.validate(k)

    def __setitem__(self, k, value):
        self.validate(k)
"""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            path = folder/'client.py'
            path.write_text(child)
            self.assertIn('key = (key,)',protocol_consistency(src,folder,3).split('def normalize')[0])
            path.write_text(child.replace('Cache(Store)','Cache(Other)'))
            self.assertIsNone(protocol_consistency(src,folder,3))

    def test_visitor_inference_requires_corroborating_guards(self):
        from repair_context import visitor_edit
        src = """class Format:
    def convert(self, x):
        a, b = split(x)
        if b.available and not x.local:
            return self.format_pair(a,x)

    def format_pair(self, left, right):
        title = self.visit(left)
        return title + str(right.fields[2])

    def check(self, flag):
        return flag.local or flag.named

    def allow(self, flag):
        return flag.local or flag.named
"""
        updated = visitor_edit(src,2)
        self.assertIn('str(self.visit(right.fields[2]))',updated)
        self.assertIn('b.local or b.named',updated)
        self.assertIsNone(visitor_edit(src.split('def allow')[0],2))

    def test_nested_annotation_uses_outer_edge(self):
        from repair_context import layout_edit
        src = """def attach(text, label):
    text = text.replace(label, '')
    if ']' in text:
        placed = True
        text = text.replace(']', ']' + ' ' + label)
    return text
"""
        updated = layout_edit(src,3,'[[] label ]\n[[]] label')
        scope = {}
        exec(updated,scope)
        self.assertEqual(scope['attach']('[[]]\n[]','label'),'[[]] label\n[]')
        self.assertIsNone(layout_edit(src,3,'[[]] label'))

    def test_grouping_lookup_distinguishes_inherited_and_unrelated_formatters(self):
        from repair_context import grouping_sites
        source = """class Writer:
    def combine(self, values):
        if len(values) == 1:
            return 'value' + '-' + values[0]
        else:
            return 'value' + '-(%s)' % '+'.join(values)
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root/'base.py').write_text(source)
            (root/'child.py').write_text(source.replace('Writer:', 'Subclass(Writer):'))
            issue = 'Got `a-b-c`, expected `a-(b-c)`'
            self.assertEqual(grouping_sites(root,issue),[('base.py',3,3)])
            self.assertEqual(grouping_sites(root,'Subclass '+issue),[('child.py',3,3)])
            (root/'child.py').write_text(source.replace('Writer:', 'Other:'))
            self.assertEqual(len(grouping_sites(root,issue)),2)

class EvidenceTests(unittest.TestCase):
    def test_literal_diagnostic_precedes_named_method(self):
        from repair_context import evidence_line
        rows = ['# convert(x)', 'async def convert(x):','    raise ValueError("bad input [x]")']
        self.assertEqual(evidence_line(rows,'convert(x) failed'),2)
        self.assertEqual(evidence_line(rows,'convert(x) failed\nValueError: bad input [x]'),3)
        self.assertIsNone(evidence_line(rows,'Something broke'))
