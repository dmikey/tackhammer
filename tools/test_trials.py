from pathlib import Path
import json,tempfile,unittest
from promote_specialists import task_id,wins
from specialist_trials import PROFILES,beats,score,validate,conversations


class Trials(unittest.TestCase):
    def test_profiles(self):
        self.assertEqual(len(PROFILES),36)
        for k,(model,mix) in PROFILES.items():
            self.assertIn(k,dict(mix))
            self.assertTrue(all(PROFILES[name][0]==model for name,_ in mix))

    def test_checks(self):
        self.assertTrue(score('{"b":2, "a":3}',{'json':{'a':3,'b':2}}))
        self.assertFalse(score('sure',{'exact':'OK'}))
        self.assertFalse(score('red blue pink',{'include':['red','blue'],'exclude':['pink']}))
        self.assertFalse(score('red blue',{'include':['red','blue'],'min_words':3}))
        for bad in ({},{'include':[]},{'exact':''},{'min_words':1}):
            with self.assertRaises(ValueError):validate(bad)

    def test_no_regression(self):
        gain=dict(candidate=[True,True],previous=[True,False],base=[False,True])
        self.assertTrue(beats([gain]))
        self.assertFalse(beats([{**gain,'base':[True,True]}]))
        self.assertFalse(beats([gain,gain,dict(gain,candidate=[False,True])]))
        row=dict(id='r',expected='log',candidate='log',previous='read',base='status')
        self.assertFalse(wins([row,row,dict(row,previous='log',candidate='status')]))

    def test_heldout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            cases=root/'cases'
            train=root/'train'
            cases.write_text('\n'.join(json.dumps(dict(specialist='intent',turns=[
                dict(user=f'question {i}',checks={'exact':'a'}),
                dict(user=f'correction {i}',checks={'exact':'b'})])) for i in range(12)))
            def reserve():return conversations(cases,[train],root/'ledger','intent',task_id)
            train.write_text(json.dumps({'prompt':'Correction  10'}))
            with self.assertRaises(ValueError):reserve()
            train.write_text(json.dumps({'prompt':'unrelated'}))
            self.assertEqual(len(reserve()),12)
            with self.assertRaises(FileExistsError):reserve()
