"""Compile synthetic fixtures only. Never execute the generated application."""
import shutil
import subprocess
import unittest

from project_creation import js_eof_candidate


class RepairTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'node --check unavailable')
    def test_missing_closures(self):
        fixtures = [
            (b'const service = http.createServer((req,res) => {\n  res.end("done");\n',
             b'});', b'service.listen(3000);\nmodule.exports = service;'),
            (b'function scale(x) {\n  return x*2;\n', b'}', b'module.exports = {scale};'),
            (b'const page = `<!DOCTYPE html>\n<html></html>', b'`;', b'\nserve(page);'),
            (b'const list = [1, 2', b'];', b''),
            (b'console.log(42', b');', b''),
        ]
        for head, closure, tail in fixtures:
            with self.subTest(head=head):
                original = head + tail
                repaired = js_eof_candidate(original)
                self.assertEqual(repaired[len(head):].removesuffix(tail).strip(), closure)
                for script, valid in [(original, False), (repaired, True)]:
                    result = subprocess.run(['node', '--check', '-'], input=script, capture_output=True)
                    self.assertEqual(result.returncode == 0, valid, result.stderr)

    def test_ambiguous_or_complete(self):
        for src in [b'const n = 1;', b'const f = () => { if (x) {', b'f(`unfinished',
                    b'const page = `<html></html>`;']:
            self.assertEqual(js_eof_candidate(src), src)
