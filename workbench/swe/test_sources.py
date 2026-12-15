import tempfile
import unittest
from pathlib import Path

from focus import sources


class SourceWalkTests(unittest.TestCase):
    def test_sorted_regular_python_files_within_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('z.py', 'a/b.py', 'a/a.py', 'a.py', '.hidden/c.py',
                         'tests/t.py', 'test_mod.py', 'build/out.py', 'doc/x.py',
                         'venv/site/lib.py', 'nested/example.txt'):
                path = root / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.touch()
            (root / 'alias.py').symlink_to(root/'z.py')
            (root / 'loop').symlink_to(root)
            with (root / 'oversize.py').open('wb') as f:
                f.truncate(1500001)
            self.assertEqual([str(path.relative_to(root)) for path in sources(root)],
                             ['a/a.py', 'a/b.py', 'a.py', 'z.py'])
