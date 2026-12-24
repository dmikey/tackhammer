import unittest
from unittest.mock import Mock
from contrast_retry import revise,validate
from repair_evidence import rank_evidence


class Retry(unittest.TestCase):
    def test_unchanged_and_broken(self):
        source='def f(x):\n    return x\n'
        for proposed in [source,source+'    pass\n', 'return 2', 'x = 1\nx = 2\n']:
            with self.assertRaises((ValueError,SyntaxError)):
                validate(source,proposed,'a.py')

    def test_dependent_assignment(self):
        validate('x = 0','x = 1\nx = x + 2','a.py')

    def test_diagnostic(self):
        ask=Mock(side_effect=['wrong order','EDIT 2 2\nreturn x\n    pass','EDIT 2 2\nreturn -x'])
        result=revise('def f(x):\n    return x\n','negate','a.py',1,2,str,ask)
        self.assertEqual(result,'def f(x):\n    return -x\n')
        self.assertIn('unreachable',ask.call_args.args[1])

    def test_scope(self):
        submit=Mock()
        ask=Mock(side_effect=['bad line','EDIT 24 24\nx=1','EDIT 27 27\nx=1'])
        revise('x=0\n'*30,'fix','a.py',2,3,submit,ask,'external evidence')
        submit.assert_not_called()

    def test_decline(self):
        ask=Mock(return_value='OUTSIDE')
        self.assertIsNone(revise('x=1','task','a.py',1,1,str,ask))
        self.assertEqual(ask.call_count,1)

    def test_rank(self):
        a,b,c,d=[('a.py',i,i+3) for i in (1,3,9,17)]
        self.assertEqual(rank_evidence([(a,100,True),(b,2,True),(c,1,True),(d,300,False)],
                                       [.8,.7,.6,.01]),[a,c])
        self.assertEqual(rank_evidence([(a,1,True),(c,1,False)],[float('nan'),0]),[])

class Evidence(unittest.TestCase):
    def test_local_evidence_only(self):
        import tempfile
        import numpy as np
        from pathlib import Path
        from repair_evidence import retrieve
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            (root/'main.py').write_text('print(1)')
            (root/'related.py').write_text('def testable():\n    return 42\n')
            (root/'link.py').symlink_to(root/'related.py')
            target=('main.py',1,1)
            candidates=[(target,99,True),(('link.py',1,2),90,True),(('related.py',1,2),40,True)]
            encoder=Mock()
            encoder.encode.return_value=np.array([[1.,0.],[1.,0.]])
            rows=retrieve(root,'failure',target,'',candidates,encoder)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0][0][0],'related.py')
            self.assertEqual(len(encoder.encode.call_args.args[0]),2)
            self.assertLess(len(rows[0][1]),600)

    def test_only_replay_available_evidence(self):
        def rejected(_):
            raise ValueError('Checkout test failed')
        ask=Mock(side_effect=['wrong op','EDIT 1 1\nx = 7'])
        with self.assertRaisesRegex(ValueError,'Checkout test failed'):
            revise('x = 1','update','a.py',1,1,rejected,ask)
        self.assertEqual(ask.call_count,2)

    def test_ranked_shortlist_includes_scored_location(self):
        import tempfile
        from pathlib import Path
        import agent_replay
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            (root/'values.py').write_text('def normalize(value):\n    return value.strip()\n')
            evidence={}
            agent_replay.ranked(root,'normalize fails for an empty string',evidence)
            location,score,grounded=evidence['_shortlist'][0]
            self.assertEqual(location[0],'values.py')
            self.assertGreater(score,0)
            self.assertIsInstance(grounded,bool)

class TruncatedEdit(unittest.TestCase):
    def test_requires_complete_retry(self):
        for suffix in ('','\nEND_EDIT','\nEND_EDIT\nmore'):
            ask=Mock(side_effect=['incorrect value','','EDIT 1 1\nx=2'+suffix])
            result=revise('x=1\n','adjust','a.py',1,1,str,ask)
            self.assertEqual(result,'x=2\n' if suffix=='\nEND_EDIT' else None)
            self.assertEqual(ask.call_count,3)

class PackageEvidence(unittest.TestCase):
    def test_module_needs_unique_code_and_literal(self):
        import tempfile
        from pathlib import Path
        from repair_evidence import package_anchor
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            folder=root/'lib/io/render'
            folder.mkdir(parents=True)
            source="def format_cells(x):\n    return '<cell>' + x\n"
            (folder/'table.py').write_text(source)
            report='Bad cell display\nlib.io.render prints <cell> twice'
            self.assertEqual(package_anchor(root,report),('lib/io/render/table.py',1,2))
            self.assertIsNone(package_anchor(root,report.replace('cell','index')))
            (folder/'other.py').write_text(source)
            self.assertIsNone(package_anchor(root,report))

    def test_single_expression_after_bad_block(self):
        ask=Mock(side_effect=['wrong operation on line 2','EDIT 2 2\n    return (','return -n'])
        result=revise('def f(n):\n    return n\n','negate','a.py',1,2,str,ask)
        self.assertEqual(result,'def f(n):\n    return -n\n')

class RejectedAction(unittest.TestCase):
    def test_rejection_is_data(self):
        ask = Mock(return_value='OUTSIDE')
        revise('value = 1\n', 'increase value', 'mod.py', 1, 1, str, ask,
               failure='unexpected indent')
        system,context,_ = ask.call_args.args
        self.assertIn('unexpected indent',context)
        self.assertNotIn('unchanged',system)
        self.assertEqual(ask.call_count,1)

    def test_relative_indentation_with_nested_change(self):
        from contrast_retry import checked_edit
        src = 'def adjust(x):\r\n    if x:\r\n        return x\r\n    return 0\r\n'
        edit = 'EDIT 2 3\nif x:\n    return x + 1'
        self.assertEqual(checked_edit(edit,src,src.splitlines(True),'a.py',1,4),
                         src.replace('return x','return x + 1'))

    def test_inconsistent_block_stays_rejected(self):
        from contrast_retry import checked_edit
        src = 'def f(x):\n    if x:\n        return x\n'
        with self.assertRaises(IndentationError):
            checked_edit('EDIT 2 3\nif x:\nreturn 3',src,src.splitlines(True),'a.py',1,3)

class LateStatement(unittest.TestCase):
    def test_repair_after_docstring(self):
        from contrast_retry import retry_region
        source='def refresh(data):\n    """\n'+'    do not edit data.lookup()\n'*66+'    """\n    return data.lookup()\n'
        first,last,signature=retry_region(source,'refresh() returns stale values from lookup()',1,70)
        self.assertTrue(first<=70<=last and last-first<36)
        self.assertIn('def refresh(data)',signature)
        self.assertNotIn('do not edit',signature)

    def test_error_site_over_header(self):
        from contrast_retry import retry_region
        source='def read(x):\n'+'    x += 1\n'*80+'    raise ValueError("no active reader found")\n'
        first,last,_=retry_region(source,'read(x)\nValueError: no active reader found',1,82)
        self.assertTrue(first<=82<=last and last-first<36)

    def test_no_speculation_outside_range(self):
        from contrast_retry import retry_region
        source='def read(x):\n'+'    x += 1\n'*80+'    return x\n\ndef other(): return stale()\n'
        self.assertEqual(retry_region(source,'stale() fails',1,82),(1,82,''))
        self.assertEqual(retry_region(source,'read() fails',1,20),(1,20,''))

    def test_focused_retry_never_spills_into_nearby_source(self):
        from contrast_retry import retry_region, revise
        source='def parse(data):\n    """\n'+'    large note '*400+'\n'+'    note\n'*43+'    """\n    return data.decode()\n\ndef unrelated(): pass\n'
        lo,hi,scope=retry_region(source,'decode() fails',1,48)
        ask=Mock(return_value='OUTSIDE')
        revise(source,'decode() fails','mod.py',lo,hi,str,ask,scope,focused=True)
        view=ask.call_args.args[1]
        self.assertIn('48|    return data.decode()',view)
        self.assertNotIn('note',view)
        self.assertNotIn('unrelated',view)

    def test_multiline_error_is_visible(self):
        from contrast_retry import retry_region
        source='def parse(x):\n'+'    x += 1\n'*70+'    raise ValueError(\n        "unexpected stream boundary"\n    )\n'
        lo,hi,_=retry_region(source,'ValueError: unexpected stream boundary',1,74)
        self.assertTrue(1<lo<=72<=74<=hi)


class RetryScopeTests(unittest.TestCase):
    def test_reject_unbound_keyword_read_and_correct(self):
        from contrast_retry import revise
        src = 'def normalized(total, count):\n    return total / count\n'
        replies = iter(['Count may be zero', 'EDIT 2 2\nreturn total / safe_count',
                        'EDIT 2 2\nreturn total / count if count else 0'])
        submitted=[]
        revise(src,'Avoid zero division','module.py',1,2,submitted.append,
               lambda *_:next(replies))
        self.assertEqual(submitted,[src.rstrip()+' if count else 0\n'])

    def test_default_only_keyword_is_not_a_repair(self):
        with self.assertRaisesRegex(ValueError,'default'):
            validate('print(msg)\n','print(msg, flush=False)\n','sample.py')
        validate('print(msg)\n','print(msg, flush=True)\n','sample.py')
        shadow='def relay(print, msg):\n    '
        validate(shadow+'print(msg)',shadow+'print(msg, flush=False)','sample.py')

    def test_never_discard_changed_behavior(self):
        validate('data = sorted(xs)','data = sorted(xs, reverse=True)','a.py')
        validate('data = sorted(xs)','data = sorted(xs, reverse=False)[:3]','a.py')

    def test_coordinated_edit_after_rejection(self):
        from contrast_retry import coordinated_argument
        responses=iter(['1|def render(x, decimals):\n3|return round(x,decimals)',
                        '1|def render(x, decimals=2):\n3|return round(x,decimals)'])
        src='def render(x):\r\n    """Keep this documentation."""\r\n    return round(x,2)\r\n'
        trace={}
        r=coordinated_argument(src,'Add a precision argument to render()','m.py',str,
                               lambda *_:next(responses),trace)
        self.assertIn('optional',trace['rejections'][0])
        self.assertEqual(r,src.replace('(x):','(x, decimals=2):').replace('x,2','x,decimals'))

    def test_new_parameter_fits_between_existing_arguments_and_return_type(self):
        from contrast_retry import coordinated_argument
        source='def round_value(\n    value: float,\n) -> float:\n    return round(value, 2)\n'
        answer='2|digits: int = 2,\n4|return round(value, digits)'
        revised=coordinated_argument(source,'Add a precision parameter to round_value()',
                                     'number.py',str,lambda *_:answer,{})
        self.assertEqual(revised,source.replace(') ->','    digits: int = 2,\n) ->').replace('value, 2','value, digits'))

    def test_header_target_must_not_replace_body(self):
        from contrast_retry import coordinated_argument
        source='def count(\n    items,\n):\n    for x in items:\n        print(x)\n'
        answer='2|limit=4,\n5|for x in items[:limit]:'
        revised=coordinated_argument(source,'Add an argument to count()','m.py',str,lambda *_:answer,{})
        self.assertIn('for x in items[:limit]:\n        print(x)',revised)


class ProseAnchors(unittest.TestCase):
    def test_unquoted_issue_references(self):
        from contrast_retry import retry_region
        src='def convert(src):\n'+'    src.step()\n'*90+'    return src.export_format\n'
        lo,hi,_=retry_region(src,'The export_format gets lost during conversion',1,92)
        self.assertTrue(lo>1 and lo<=92<=hi)
        other=src+'    return src.export_format\n'
        self.assertEqual(retry_region(other,'the export_format is wrong',1,93),(1,93,''))

    def test_long_tail_cannot_be_edited(self):
        from anchored_retry import anchored_retry
        src='v = 2\n#'+'x'*5000+'\nvalue = 3\n'
        trace={}
        def request(instruction,excerpt,limit):
            self.assertNotIn('value = 3',excerpt)
            return 'OLD: value = 3\nNEW: value = 4'
        self.assertIsNone(anchored_retry(src,'change value','module.py',1,3,str,request,'',trace))
        self.assertEqual(trace['anchor_visible'],[1,1])
