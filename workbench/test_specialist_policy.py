import unittest
from pathlib import Path

from specialist_policy import page_parts, specialist_parts


def candidate(path='a', **changes):
    row = dict(path=path, base='checkpoint', targets=['x', 'y'], score=.75, weight=.5)
    row.update(changes)
    return row


class PolicyTests(unittest.TestCase):
    def test_phase_isolation(self):
        for phase in ('js', 'behavior', 'repair', 'test', 'unknown', None):
            with self.subTest(phase=phase):
                self.assertEqual(page_parts(phase, [candidate(phase=phase)], base='checkpoint'), ())
                self.assertEqual(specialist_parts(phase, [candidate()], base='checkpoint'), ())
        rows = [candidate(), candidate('b', phase='js')]
        self.assertEqual(specialist_parts('js', rows, base='checkpoint'), (('b', .375),))
        self.assertEqual(page_parts('page', rows, base='checkpoint'), (('a', .375),))

    def test_compatibility_and_task_evidence(self):
        rows = [candidate('wrong', base='other', score=1),
                candidate('a', score=.5), candidate('b', targets=['z'], score=.8),
                candidate('c', targets=['y', 'x'], score=1), candidate(Path('./c'))]
        self.assertEqual(page_parts('page', rows, base='checkpoint'), (('c', .5), ('a', .25)))
        rows[3]['score'] = .5
        self.assertEqual(page_parts('page', rows, base='checkpoint'), (('b', .4),))

    def test_bounded_mix(self):
        rows = [candidate(name, score=1, weight=1) for name in 'abcd']
        self.assertEqual(page_parts('page', rows, base='checkpoint'),
                         tuple((name, 1/3) for name in 'abc'))

    def test_invalid_evidence_falls_back(self):
        rows = [None, {}, candidate(''), candidate(targets=[]), candidate(targets='abc'),
                candidate(targets=[None]), candidate(score=.499)]
        for key in ('score', 'weight'):
            for value in (True, 0, -1, 1.01, None, '1', float('nan'), float('inf')):
                rows.append(candidate(**{key: value}))
        self.assertEqual(page_parts('page', rows, base='checkpoint'), ())
        self.assertEqual(page_parts('page', [candidate(base='')], base=''), ())
        self.assertEqual(page_parts('page', None, base='checkpoint'), ())


if __name__ == '__main__':
    unittest.main()
