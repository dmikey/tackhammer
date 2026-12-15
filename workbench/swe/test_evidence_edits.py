import unittest
from evidence_edits import marked_edit, equivalent_edit


class ProposalTests(unittest.TestCase):
    def test_markers_need_both_anchors_and_valid_syntax(self):
        source = 'def normalize(x):\n    y = x\n    y = y.upper()\n    return y\n'
        block = '```python\n' + source.replace('upper()', 'lower() #modified') + '```'
        self.assertEqual(marked_edit(source, block), source.replace('upper', 'lower'))
        self.assertIsNone(marked_edit(source, block.replace('return y','return x')))
        self.assertIsNone(marked_edit(source, block.replace('lower()', 'lower(')))
        self.assertIsNone(marked_edit(source, block.replace('#modified','')))

    def test_equivalence_requires_project_predicate_and_trace(self):
        source = ('def compare(self, unit, other_unit):\n'
                  '    self.get_unit_system().check(unit)\n'
                  '    if unit != other_unit:\n        raise ValueError\n')
        issue = 'Equivalent units\nin compare\n'
        peers = ['def equivalent_units(self, a, b): pass']
        self.assertIn('not self.get_unit_system().equivalent_units(unit, other_unit)',
                      equivalent_edit(source, issue, peers))
        self.assertIsNone(equivalent_edit(source, issue, []))
        self.assertIsNone(equivalent_edit(source, 'equivalent units', peers))
