import unittest
from tool_discovery import select_action

class SpecialistRouting(unittest.TestCase):
    def test_resource_and_operation(self):
        for query, action in [
            ('Which templates exist in the checkout?', 'files'),
            ('Which documents mention startup?', 'search'),
            ('Which files have local modifications?', 'status'),
            ('Who authored the last change on our branch?', 'log'),
            ('Show the staged changes side by side.', 'diff'),
            ('Is a patch equivalent to a diff?', 'chat'),
            ('What is the purpose of git commits?', 'chat'),
            ('Do not run the shell command.', 'chat'),
        ]:
            with self.subTest(query=query):
                self.assertEqual(select_action(query), action)
