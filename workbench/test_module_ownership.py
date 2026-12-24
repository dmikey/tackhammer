import unittest
from studio_agent import focus


class ModuleOwnership(unittest.TestCase):
    def test_narrow_only_unambiguous_signatures(self):
        files = {'store.py': 'def insert(item): pass', 'view.py': 'def show(rows): pass'}
        goal = ('Use UTF-8. store.py handles persistence. insert(item) rejects blanks. '
                'view.py displays rows. show(rows) escapes markup. Both preserve spaces.')
        self.assertEqual(focus(goal, 'view.py', files),
                         'Use UTF-8. view.py displays rows. show(rows) escapes markup. Both preserve spaces.')
        self.assertNotIn('escapes', focus(goal, 'store.py', files))
        self.assertIn('rejects', focus(goal, 'view.py', list(files)))
        self.assertIn('rejects', focus(goal, 'view.py', {**files, 'other.py': files['store.py']}))
        self.assertIn('call insert', focus(goal+' Always call insert(item).', 'view.py', files))
        self.assertIn('unknown', focus(goal+' unknown(x) throws.', 'view.py', files))
        self.assertEqual(focus('Fix the bug', 'store.py', files), 'Fix the bug')

    def test_scalar_repair_requires_matching_frames_and_import(self):
        from studio_agent import scalar_argument_edit
        files = {'text.js': 'function title(word) {\n return word.toUpperCase();\n}',
                 'main.js': "const lib = require('./text');\nconst word = read();\nlib.title({ word });\n"}
        trace = ('TypeError: word.toUpperCase is not a function\n'
                 '    at Object.title (/project/text.js:2:13)\n'
                 '    at render (/project/main.js:3:4)')
        path, edit = scalar_argument_edit(files, trace)
        self.assertEqual(path, 'main.js')
        self.assertIn('lib.title(word);', edit)
        self.assertIsNone(scalar_argument_edit(files, trace.split('at render')[0]))
        self.assertIsNone(scalar_argument_edit(files, trace.replace('word.', 'str.')))
        self.assertIsNone(scalar_argument_edit(files, trace.replace('main.js:3', 'main.js:2')))
        files['main.js'] = files['main.js'].replace('./text', './other')
        self.assertIsNone(scalar_argument_edit(files, trace))
