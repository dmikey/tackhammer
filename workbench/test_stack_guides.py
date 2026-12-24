import unittest
from stack_guides import guidance

class Playbooks(unittest.TestCase):
    def test_retrieval(self):
        for prompt,expected in [
            ('Debug Node.js event loop latency under high concurrency','CPU profiles'),
            ('NodeJS heap leak after repeated requests','retained objects'),
            ('TypeScript strict unknown payload','discriminated union'),
            ('React useEffect race when fetching','stale completions'),
            ('TanStack optimistic mutation failure','roll back'),
            ('shadcn dialog focus restoration','Escape'),
            ('AWS SQS queue redelivery','dead-letter'),
            ('GCP Cloud Run revision','PORT'),
            ('Docker multi stage Dockerfile','non-root'),
            ('pacman on Arch Linux','signature checks'),
            ('AppleVM virtio loopback','host mapping'),
            ('MongoDB aggregation index','executionStats'),
            ('Postgres SQL migration rollout','backfill'),
            ('IAM least privilege audit','denied operations'),
            ('Mermaid system design flowchart','labeled edges')]:
            with self.subTest(prompt=prompt):
                hint=guidance(prompt)
                self.assertIn(expected,hint)
                self.assertLessEqual(len(hint.splitlines()),2)
    def test_unrelated(self):
        for text in ('go for it','what time is it','write a poem about a cloud','remember my name','hello','I like an apple'):
            self.assertEqual(guidance(text),'')
