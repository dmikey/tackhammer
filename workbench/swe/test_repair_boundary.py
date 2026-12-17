import unittest
from repair_boundary import transitions, omission
from repair_calibration import examples


class BoundaryTests(unittest.TestCase):
    def test_transition(self):
        src = """class Move:
    def apply(self, old_entry, new_entry):
        self.change(old_entry.key, new_entry.key)
"""
        issue = 'Move should be a no-op for an unchanged key'
        [(label, _, edit)] = transitions(src,issue)
        self.assertEqual(label,'guard')
        scope = {}
        exec(edit,scope)
        calls=[]
        op=scope['Move']()
        op.change=lambda a,b: calls.append((a,b))
        from types import SimpleNamespace
        a,b = SimpleNamespace(key=0),SimpleNamespace(key=1)
        op.apply(a,a)
        op.apply(a,b)
        self.assertEqual(calls,[(0,1)])
        for other in [src.replace('        self.change','        for pair in pairs:\n            self.change'),
                      src.replace('new_entry.key','new_entry.name')]:
            self.assertFalse(list(transitions(other,issue)))
        self.assertFalse(list(transitions(src,'Move changes a key')))

    def test_optional_hook(self):
        src = """class Header:
    def page_key(self, item):
        if item:
            item += 'x'
        return item
class Footer:
    def page_key(self, item):
        return ''
"""
        issue = "Omit Header's page_key"
        self.assertIn("return ''", omission(src,5,issue).split('class Footer')[0])
        self.assertIsNone(omission(src,5,'Explain Header page_key'))
        self.assertIsNone(omission(src,5,issue.replace('Header','Other')))
        self.assertIsNone(omission(src.replace("return ''","return item"),5,issue))

    def test_separation(self):
        train,dev,test=({q[:500] for _,q in examples(s)} for s in ('train','dev','test'))
        self.assertFalse((train & dev) | (train & test) | (dev & test))
