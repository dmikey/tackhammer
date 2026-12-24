import unittest
from unittest.mock import Mock,patch
import numpy as np
from reconstruct import compute,source,messages,retrieve,infer

def pair(user,answer):
    return dict(user=user,assistant=answer)

class Reconstruction(unittest.TestCase):
    def test_replay(self):
        text='I have [19, 27, 41]. Sum the last two. Only give the number.'
        value,trace=compute('sum(src[-2:])',text)
        self.assertEqual(trace,[('src[-2:]',[27,41]),('sum(src[-2:])',68)])
        out,_=compute('sum(src[-2:])-27+31-prev','There were 31, not 27. How much more?',text,value)
        self.assertEqual(out,4)
        self.assertEqual(source(text),[19,27,41])
    def test_text(self):
        q='Reverse "abcdef" and take 3. Give just the result.'
        prev,trace=compute('src[::-1][:3]',q)
        self.assertEqual(prev,'fed')
        self.assertEqual(compute('prev.upper()+src[1]','Capitalize it and append the second original letter',q,prev)[0],'FEDb')
    def test_bad(self):
        for expr in ['src.__class__','open(src)','300+400','src*100','globals()', '42', 'unknown[2]']:
            with self.assertRaises((ValueError,KeyError,TypeError)):
                compute(expr,'Sum [2,3,6]. Return only the number.')
    def test_reset(self):
        a=pair('Reverse "leaf", only give the result.','fael')
        for barrier in [dict(a,outcome='needs-work'),dict(a,observation='READ'),pair('new topic: books','sure'),dict(a,source_paths=['a.md'])]:
            self.assertIsNone(retrieve([a,barrier],'Now use the original.'))
        self.assertIsNone(retrieve([a],'Sort [3,2]. Return just the result.'))
        self.assertEqual(retrieve([a,pair('thanks','sure')],'Now use the original.')[1],'fael')
    def test_semantic(self):
        rows=[pair('How many vans total for 5 shifts of 4? Only the number.','20'),
              pair('Calculate 3 + 4. Just the result.','7')]
        q='Go back to the earlier vans calculation.'
        self.assertEqual(retrieve(rows,q,lambda t:np.array([[1,0],[0,1],[1,0]]))[1],20)
        self.assertIsNone(retrieve(rows,q,lambda t:np.array([[1,0],[1,0],[1,0]])))
    def test_plan_mismatch(self):
        q='Total for 6 days with 7 orders each? Just the number.'
        def trial(answer):
            gen=Mock(side_effect=[dict(ids=[1]),dict(ids=[2],peak=1,tps=2)])
            tok=Mock()
            tok.decode.side_effect=['6*7','6*8']
            bank=Mock()
            with patch('reconstruct.checked_folder',side_effect=lambda p,b:p),patch('pathlib.Path.read_text',return_value='{"first":0,"next":0.25}'):
                out=infer({'history':[pair(q,answer)]},'Actually 8 each. Just the result.',None,tok,bank,'b',gen,None,Mock())
            self.assertEqual(out['answer'],'48')
            bank.select.assert_called_with(None)
            bank.compose.assert_called_once()
            return gen.call_args.args[2][-1]['content']
        self.assertIn('Plan:',trial('42'))
        self.assertNotIn('Plan:',trial('43'))
    def test_demo(self):
        import json,sys
        from reconstruct import worked_example
        model=Mock()
        rows=[json.dumps(['Original: first\nRequest: second','prev + 1']).encode()]
        vectors=np.asarray([[1.,0.]])
        with patch.dict(sys.modules,{'vectors':Mock(encoder=Mock(return_value=model))}), \
             patch('reconstruct.examples',return_value=(vectors,vectors,rows)):
            model.encode.return_value=np.asarray([[1.,0.],[1.,0.]])
            result=worked_example(None,'original','update')
            self.assertEqual([m['role'] for m in result],['user','assistant'])
            self.assertEqual(result[1]['content'],'prev + 1')
            model.encode.return_value=np.asarray([[0.,1.],[1.,0.]])
            self.assertIsNone(worked_example(None,'original','unrelated'))

    def test_standalone_never_loads_revision_weights(self):
        query='At 7 markets, 13 vendors each arrive and 4 leave. Give just the total.'
        with patch('reconstruct.checked_folder') as folder:
            for req in ({}, {'history':[pair('new topic','ok')]}):
                self.assertIsNone(infer(req,query,None,None,None,None,None,None,None))
            folder.assert_not_called()

    def test_coverage_review(self):
        import plan_executor as planner
        from pathlib import Path
        import json
        query='6 vans carried 13 parcels each, 3 vans carried 11 each, 5 were lost. Total only.'
        self.assertEqual(planner.missing_inputs('6*(13+11)-5',query),['3'])
        self.assertEqual(planner.missing_inputs('6*13+3*11-5',query),[])
        self.assertEqual(planner.missing_inputs('sum([9,4])','Add the first two of [9,4,6].'),[])
        path=Path(planner.__file__).with_name('plans-v3')/'manifest.json'
        if not path.is_file():self.skipTest('optional adapter absent')
        gen=Mock(return_value=dict(ids=[1],tps=1,peak=2))
        tok=Mock()
        tok.decode.side_effect=['6*(13+11)-5','6*13+3*11-5']
        result=planner.infer({},query,None,tok,Mock(),json.loads(path.read_text())['base'],
                             gen,None,Mock(),review_inputs=True)
        self.assertEqual(result['answer'],'106')
        self.assertEqual(gen.call_count,2)
        self.assertIn('Unused quantities: 3',gen.call_args.args[2][-1]['content'])
