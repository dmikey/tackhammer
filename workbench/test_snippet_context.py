import unittest
from snippet_context import context, trace


class Snippets(unittest.TestCase):
    def test_arithmetic(self):
        code='def f(seq): return sum(n*n for n in seq if n < 0)'
        self.assertEqual(trace(code,'[-4, 9, -4]'),'32')
        self.assertEqual(trace(code,'[]'),'0')

    def test_no_execution_or_unbounded_math(self):
        for expr in ('unknown(x)','x ** 999999','x.real','1 // x','x * "text"'):
            self.assertIsNone(trace(f'def f(items): return [{expr} for x in items]', '[0,5]'))

    def test_shared_example(self):
        q={'main_history':[dict(assistant='```python\ndef f(nums): return [v+1 for v in nums]\n```')],
           'instruction':'What would it return for [6, -1, 6]? Just the list.'}
        self.assertEqual(context(q)[2],'[7, 0, 7]')
        for prompt in ['What about tomorrow?', 'What does the terminal print for [1]?', '/run [6]', 'Show me invoices [1]']:
            self.assertIsNone(context(dict(q,instruction=prompt)))
        self.assertIsNone(context(dict(q,pending_tool='review')))

    def test_array_pipeline(self):
        from snippet_context import trace_strings
        code='function clean(xs) {return xs.map(x => x.trim().toUpperCase()).filter(v => v.length >= 2);}'
        self.assertEqual(trace_strings(code, "[' xi ', ' ', 'z', 'Xi']"), '["XI", "XI"]')
        self.assertIsNone(trace_strings(code.replace('trim','unknown'),"[' xx ']"))
        self.assertIsNone(trace_strings(code,"[load()]"))

    def test_control_and_data_flow_review(self):
        from snippet_context import revision_warning
        bad='function cost(x) { if (x < 1) { return x * 2; } return x * 2; }'
        self.assertTrue(revision_warning(bad))
        self.assertTrue(revision_warning('a + Number.isInteger(b) ? b : 0'))
        self.assertFalse(revision_warning('a + (Number.isInteger(b) ? b : 0)'))
        self.assertFalse(revision_warning(bad.replace('} return x * 2;', '} return x;')))
        chain='const memo = new Set(); rows.filter(r => !memo.has(r.id)).map(r => { memo.add(r.id); return r; });'
        self.assertTrue(revision_warning(chain))
        self.assertFalse(revision_warning(chain.replace('memo.add','other.add')))
        self.assertFalse(revision_warning('function ok(x) {return Number.isFinite(x)}'))

    def test_revision_invariants(self):
        from snippet_context import revision_warning,revision_guidance
        self.assertIn('seed',revision_warning('let total = data[0]; for(let j=1;j<data.length;j++){if(typeof data[j] === "number") total += data[j];}'))
        self.assertFalse(revision_warning('let acc=0; for(let j=0;j<a.length;j++){if(typeof a[j]==="number")acc+=a[j];}'))
        self.assertIn('swap',revision_guidance('Allow interval endpoints in either order'))
        self.assertFalse(revision_guidance('Reverse the list'))

    def test_input_contracts_compose_without_changing_calculation(self):
        from snippet_context import input_revision
        source='function span(start, end) { return end - start; }'
        out=input_revision(source,'Accept endpoints in either order.')
        self.assertIn('[end, start]',out)
        out=input_revision(out,'Return false if any parameter is not an integer.')
        self.assertLess(out.index('Number.isInteger'),out.index('start > end'))
        self.assertIn('return end - start;',out)
        self.assertIsNone(input_revision(source,'Handle reversed bounds and change the formula too.'))
        self.assertIsNone(input_revision('function f(a,b) {return a+b}', 'Normalize unordered limits.'))
        self.assertIsNone(input_revision('function f(a=7) {return a}', 'Return null if any input is not a number.'))

    def test_filter_before_aggregation(self):
        from snippet_context import input_revision
        source='function clean(data) { return data.map(x => x.trim()); }'
        revised=input_revision(source,'Ignore non-string elements.')
        self.assertIn("typeof item === 'string'",revised)
        self.assertTrue(revised.endswith('return data.map(x => x.trim()); }'))

    def test_type_check_uses_request(self):
        from snippet_context import revision_warning
        body="function f(data) { return data.map(x => x).join('-'); }"
        self.assertTrue(revision_warning(body,'Return an array of identifiers'))
        self.assertFalse(revision_warning(body,'Return a string of identifiers'))

    def test_normalize_keys_only(self):
        from snippet_context import input_revision
        src='function f(rows) { const memo = new Set(); return rows.filter(r => { if(memo.has(r)) return false; memo.add(r); return true; }); }'
        for rule,method in [('ignoring case','toLowerCase'),('ignoring surrounding whitespace','trim'),('using unicode normalization','normalize')]:
            out=input_revision(src,'Compare strings '+rule+', preserving the original casing.')
            self.assertEqual(out.count('.'+method+'()'),2)
            self.assertIn('return rows.filter',out)
        self.assertIsNone(input_revision(src.replace('memo.add(r)','memo.add(k)'), 'Compare ignoring case'))
        self.assertIsNone(input_revision(src,'Compare ignoring case and sort by length'))
