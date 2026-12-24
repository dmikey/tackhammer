"""Exercise the production Swift route with no model or project mutation."""
import json,shutil,subprocess,tempfile,unittest
from pathlib import Path

@unittest.skipUnless(shutil.which('swiftc'),'requires Swift')
class WorkspaceRouting(unittest.TestCase):
    def test_conversation_contrasts(self):
        root=Path(__file__).resolve().parent
        code=(root/'CodingTasks.swift').read_text().split('enum WorkspaceIntent {',1)[1].split('\n}',1)[0]
        swift='import Foundation\nenum WorkspaceIntent {'+code+'\n}\n'+'''
let model=try JSONDecoder().decode([String:[String:Double]].self,from:Data(contentsOf:URL(fileURLWithPath:"workspace-intent.json")))
while let text=readLine() {
    print(WorkspaceIntent.classify(String(text.dropFirst()),following:text.first=="1",model:model))
}
'''
        tests={
          'start':['Can the team put the website together and track it in phases?',
                   'Get the bots to ship a mobile app in stages.',
                   'Can you implement billing with separate boards?',
                   'Build a full stack app in stages','Create a dashboard and assign tasks to the bots',
                   'Use a bot to implement this and track progress on the board'],
          'status':['Where did we leave off?', "Who's doing what?",'What is on hold?',
                    'How many are waiting for a review?', 'Do we have a blocker?',
                    'Which parts are done?','Any risks?','Who is handling these tasks?','What is still waiting?'],
          'other':['What is the progress of the lunar eclipse?','Could we discuss what the team might build?',
                   'Write a proposal for how the bots would implement it','Build a website about the history of Kanban',
                   "Please don't queue work for my bots",'Create a board game','Can you help me plan a poem?'],
          'help':['Can your bots help plan software?','How do I use your tools?','Can you tell me what permissions you have?']}
        rows=[(k,'1'+q) for k,v in tests.items() for q in v]+[('other','0Where did we leave off?')]
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/'main.swift';f.write_text(swift)
            result=subprocess.run(['swift','-module-cache-path',folder+'/cache',str(f)],cwd=root,input=''.join(q+'\n' for _,q in rows),text=True,capture_output=True,timeout=80)
            self.assertEqual(result.returncode,0,result.stderr)
            answers=result.stdout.splitlines()
            self.assertEqual(len(answers),len(rows))
            for (expected,prompt),got in zip(rows,answers):
                with self.subTest(prompt=prompt):self.assertEqual(got,expected)
