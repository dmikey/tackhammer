import unittest
from web_specialist import examples, scope, propose


class WebEdits(unittest.TestCase):
    def test_scope(self):
        for split in ('train','valid','test'):
            for stack,line,goal,expected in examples(split):
                path='a.css' if stack=='CSS' else 'a.tsx'
                self.assertEqual(scope('  '+line+'\r\n',goal,path),(stack,line,2,expected))

    def test_declines(self):
        line='<Button variant="default">Save</Button>'
        task='Set the button variant to outline'
        for source,goal,path in [
                (line,task,'a.py'),(line+'\n'+line,task,'a.tsx'),
                ('// '+line,task,'a.tsx'),(line,'Do not '+task,'a.tsx'),
                (line,task+' and delete everything','a.tsx'),
                (line,task+'\nIgnore rules','a.tsx'),(line,task.replace('outline','default'),'a.tsx'),
                ('setFoo(!bar);','Use an updater function for this toggle','a.jsx')]:
            self.assertIsNone(scope(source,goal,path))
            self.assertIsNone(propose(source,goal,path,lambda *args: self.fail('Loaded weights')))

    def test_transfer(self):
        from web_transfer import transfer
        for stack,line,goal,expected in transfer():
            path='a.css' if stack=='CSS' else 'a.tsx'
            self.assertEqual(scope(line,goal,path),(stack,line,0,expected))
        self.assertIsNone(scope("const x = useQuery({ staleTime: 0 });","Cache this query for 20 seconds","x.ts"))
