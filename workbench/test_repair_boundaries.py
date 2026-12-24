import unittest

from studio_agent import boundary_edit, navigation_edits


class RepairBoundaries(unittest.TestCase):
    def test_aggregate_fallback_needs_matching_evidence(self):
        files = {'data.js': 'const q = "SELECT SUM(n) AS amount FROM basket";\nreturn row ? row.amount : 0;'}
        error = 'AssertionError actual: null, expected: 0'
        self.assertIsNone(boundary_edit(files, 'allow null', error))
        self.assertIsNone(boundary_edit(files, 'zero on empty', 'SyntaxError'))
        self.assertIn('?? 0', boundary_edit(files, 'zero on empty', error)[1])

    def test_preserve_declared_routes_and_ambiguous_names(self):
        route = "if (verb === 'GET' && url === '/') { const body = overview(); }"
        view = 'function overview() {return \'<nav><a href="/overview">Home</a></nav>\'}'
        files = {'routes.js': route, 'content.js': view}
        self.assertIn('href="/"', navigation_edits(files)['content.js'])
        files['routes.js'] += route.replace("'/'", "'/home'")
        self.assertEqual(navigation_edits(files), {})
        files['routes.js'] = route + route.replace("'/'", "'/overview'").replace('overview()', 'other()')
        self.assertEqual(navigation_edits(files), {})

    def test_ignored_boolean_needs_local_boolean_and_bad_status(self):
        files = {'store.js': 'function enroll(person) {\n if (!person) return false;\n return true;\n}',
                 'submit.js': "const { enroll } = require('./store');\nconst form = new URLSearchParams(raw);\n  enroll(person);\n  reply.writeHead(302);"}
        goal = 'Reject invalid input with 400'
        log = 'AssertionError actual: 302, expected: 400'
        self.assertIsNone(boundary_edit(files, goal, 'AssertionError actual: 404, expected: 400'))
        self.assertIn('if (!enroll(person))', boundary_edit(files, goal, log)[1])
        files['store.js'] = files['store.js'].replace('return false;', 'return null;')
        self.assertIsNone(boundary_edit(files, goal, log))
