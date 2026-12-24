from unittest import TestCase
import base64
import numpy as np
from types import SimpleNamespace
from retrieval import brief_excerpt
from memory_router import stored_vectors
from intent_plan import resolve


class Continuity(TestCase):
    def test_bound(self):
        text='Build a service.\n'+'filler '*180+'\nNever send TSK-65 externally.\n'+'other '*100+'\nUse the newer design.'
        for limit in (160,480):
            brief=brief_excerpt(text,'Continue TSK-65',limit)
            self.assertLessEqual(len(brief),limit)
            self.assertIn('Never send TSK-65 externally.',brief)
            self.assertTrue(brief.endswith('Use the newer design.'))
            self.assertTrue(brief.startswith('Build a service.'))

    def test_vectors(self):
        def fact(value,text):
            return dict(text=text,vector=base64.b64encode(np.full(256,value,dtype='<f2').tobytes()))
        rows=list(stored_vectors(SimpleNamespace(np=np),[fact(0,'invalid'),fact(np.nan,'bad'),fact(20,'Short drafts'),fact(.5,' SHORT  drafts ')]))
        self.assertEqual(len(rows),1)
        self.assertAlmostEqual(float(np.linalg.norm(rows[0][2])),1.)

    def test_resume(self):
        ref=dict(thread='local',server='s',workflow='monitor',job_id='7')
        req=dict(instruction='Resume monitoring the previous job',session_id='local',_interactive=True,
                 mcp_servers=['Atlas'],mcp_keys=['s'],mcp_context='s',mcp_refs=[ref],
                 history=[dict(response_state='waiting'),dict(response_state='discovered')])
        self.assertEqual(resolve(req,None,print).stage,'monitor')
        for changes in [dict(session_id='foreign'),dict(history=[dict(response_state='verified')]),
                        dict(history=[dict(response_state='waiting',origin_chat='elsewhere')]),
                        dict(instruction='Go ahead')]:
            self.assertIsNone(resolve(dict(req,**changes),None,print))

    def test_file_boundaries(self):
        from project_creation import single_source
        self.assertEqual(single_source('x.js','```js\nx()\n```'),b'x()')
        for text in ('x()\ny.js\ny()', 'x()\n```\ny()', '  '):
            with self.assertRaises(ValueError):
                single_source('x.js',text)

    def test_pending_selection(self):
        from conversation_plan import classify
        turn=dict(user='Write a brief',assistant='Which tone?\n1. Warm\n2. Formal',response_state='waiting')
        request=dict(instruction='Go for it', history=[turn],_interactive=True)
        self.assertEqual(classify(request,lambda *args:'WRITE'),'clarify')

    def test_fenced_failure(self):
        from repair_reproduction import extract
        example='  ``` Python3\r\n  import math\r\n  math.sqrt(-1)\r\n  ```\r\n'
        trace='Traceback (most recent call last):\nValueError: math domain error'
        self.assertEqual(extract(example+trace).strip(),'import math\nmath.sqrt(-1)')
        for text in (example,example+example+trace,'should raise\n'+example+trace):
            self.assertIsNone(extract(text))

    def test_retry_only_invalid_file(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import project_agent
        with TemporaryDirectory() as root, patch('plan_review.module_plan',return_value={'helper.py':'def square(n)'}), \
                patch('engineering.draft_file',side_effect=['def square(n): return n*n','main.py\nimport helper\nhelper.py\npass','import helper\nprint(helper.square(3))']) as draft, \
                patch('tool_guest.manifest',return_value=Path(root)/'absent'):
            req=dict(mode='Automatic',instruction='Build a Python app that squares numbers',root=root,permissions='Auto')
            project_agent.run(req,lambda *_:None,None,None,lambda:None)
            self.assertEqual([c.args[1] for c in draft.call_args_list],['helper.py','main.py','main.py'])
            self.assertEqual((Path(root)/'helper.py').read_text(),'def square(n): return n*n')

    def test_late_diagnostic(self):
        from project_creation import repair_context
        text='// ok\n'*500+'broken();\n'+'// ok\n'*300
        report=repair_context('worker.js',text,'/project/worker.js:501\n'+'detail '*100+'SyntaxError')
        self.assertIn('broken();',report)
        self.assertIn('SyntaxError',report)
        self.assertLess(len(report),1700)

    def test_startup_repair(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import project_agent
        with TemporaryDirectory() as root, patch('plan_review.module_plan',return_value={'logic.js':'exports a value'}), \
                patch('engineering.draft_file',side_effect=['module.exports = 3; throw Error()','require("./logic")','module.exports = 3']) as draft, \
                patch('tool_guest.manifest',return_value=Path(__file__)), \
                patch('tool_guest.run',side_effect=[(0,''),(1,'/project/logic.js:1\n at /project/index.js:1'),(0,''),(0,'Usage')]) as vm:
            req=dict(mode='Automatic',instruction='Build a NodeJS inventory app',root=root,permissions='Auto')
            project_agent.run(req,lambda *_:None,None,None,lambda:None)
            self.assertEqual([c.args[1] for c in vm.call_args_list],['check','smoke','check','smoke'])
            self.assertTrue(all(c.kwargs['network']==False for c in vm.call_args_list))
            self.assertEqual([c.args[1] for c in draft.call_args_list],['logic.js','index.js','logic.js'])
            self.assertNotIn('throw Error()', (Path(root)/'logic.js').read_text())

    def test_comparison_caller(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from repair_reproduction import locate
        with TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            (root/'number.py').write_text('raise TypeError()')
            (root/'order.py').write_text('if item < other: pass')
            result=dict(status='TypeError',message='ordering not supported',frames=[
                ['/repo/order.py',1,'sort'],['/repo/number.py',1,'__lt__']])
            self.assertEqual(locate(root,result),('order.py',1,1))
            result['frames'].pop(0)
            self.assertEqual(locate(root,result),('number.py',1,1))

    def test_record_schema(self):
        from record_cli import schema
        from unittest.mock import Mock
        review=Mock()
        for invalid in ('{}','{"fields":["id","code"]}','{"fields":["title","title"]}','{"fields":["x","../../z"]}'):
            review.ask.return_value=invalid
            self.assertIsNone(schema(review,''))
        review.ask.return_value='{"fields":["book","author"]}'
        self.assertEqual(schema(review,''),['book','author'])

    def test_bounds_recovery_uses_existing_early_exit(self):
        from repair_reproduction import ordering_fallback
        code='def f(x):\n    if x < 0:\n        return x\n    if x > 20:\n        return x\n    return 2*x\n'
        result={'status':'TypeError','message':'comparison not supported'}
        patch=ordering_fallback(code,2,result)
        scope={}
        exec(patch,scope)
        self.assertEqual(scope['f'](2j),2j)
        self.assertEqual(scope['f'](8),16)
        self.assertIsNone(ordering_fallback(code.replace('return x','return 3'),2,result))
        self.assertIsNone(ordering_fallback(code,2,{'status':'NameError'}))

    def test_notebook_cells(self):
        from repair_reproduction import extract
        report=('Jupyter notebook\n```python\nfrom charts import render, Plot\np = Plot()\n```\nThen:\n'
                '```\np.line()\n```\nTraceback (most recent call last):\n'
                '--> 10 out = render(o, theme=theme)\nchart.py in render(obj)\nTypeError: unsupported')
        self.assertIn('render(p.line())',extract(report))
        self.assertNotIn('other.line()',extract(report.replace('p.line()', 'other.line()')))

    def test_callback_location(self):
        from repair_reproduction import locate
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            (root/'emit.py').write_text('def draw(obj):\n    return obj\n')
            (root/'dispatch.py').write_text('draw(obj, scale=2)')
            report=dict(status='TypeError', message="draw() got an unexpected keyword argument 'scale'",
                        frames=[['/repo/emit.py',2,'format'],['/repo/dispatch.py',1,'call']])
            self.assertEqual(locate(root,report),('emit.py',1,2))
