import unittest
from feedback_cycle import choose


class DevelopmentCases(unittest.TestCase):
    def test_variety_and_control(self):
        rows = [dict(id=str(i),repo=repo,kind=kind,cost=cost)
                for i,(repo,kind,cost) in enumerate([
                    ('r','failed',1),('r','failed',3),('s','regression',5),
                    ('s','verified',2),('t','no_patch',4)])]
        result = choose(rows,4)
        self.assertEqual([r['kind'] for r in result],
                         ['failed','verified','no_patch','regression'])
        self.assertEqual(choose(list(reversed(rows)),4),result)
        self.assertEqual(len(choose(rows,30)),len(rows))

    def test_control_optional(self):
        case = dict(id='a',repo='r',kind='failed',cost=2)
        self.assertEqual(choose([case],4),[case])
        self.assertEqual(choose([],4),[])

    def test_rejected_only_does_not_retry_other_cases(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from feedback_cycle import api,rejected_cases
        ids=['case_a','case_b','case_c']
        db={k:dict(problem_statement='Add a rounding argument to show()') for k in ids}
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for key in ids:
                file=root/'predictions'/(key+'.json')
                api.freeze(file,dict(patch='' if key=='case_c' else 'patch'))
                api.freeze(root/'checks'/file.name,dict(prediction=api.sha(file)))
            edits=[dict(path='demo.py',before='def show(x): return x',
                        after='def show(x): return round(x, 2)'),
                   dict(path='demo.py',before='def show(x): return x',
                        after='def show(x, places=2): return round(x, places)')]
            with patch('replay_guard.prepare',side_effect=edits):
                chosen=list(rejected_cases(root,root,[dict(id=k) for k in ids],db,dict(ids=ids)))
            self.assertEqual(chosen,[dict(id='case_a')])


class LiveComparison(unittest.TestCase):
    def test_empty_submission_requires_valid_baseline(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from compare_lite import summarize
        from feedback_cycle import api
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            ids=[str(i) for i in range(300)]
            api.freeze(root/'manifest.json',dict(ids=ids))
            api.freeze(root/'sealed.json',dict.fromkeys(ids,'signature'))
            for key,valid in [('0',False),('1',True)]:
                api.freeze(root/'grades'/(key+'.json'),dict(
                    id=key,prediction='signature',base=dict(baseline=valid),receipt={}))
            with patch('compare_lite.sha',return_value='signature'), patch(
                    'compare_lite.load_prediction',return_value=dict(seconds=1,patch='')):
                with self.assertRaises(FileNotFoundError):
                    summarize(root,'grades')
                stats,_=summarize(root,'grades',partial=True)
                self.assertEqual(stats['outcomes'],dict(pending=298,blocked=1,no_patch=1))
