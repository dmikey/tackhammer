import unittest
from unittest.mock import patch
from studio_agent import related_modules,complete_selection,parse
from code_links import requested_peer


class CodeLinks(unittest.TestCase):
    def test_signature_and_changed_draft(self):
        cache={}
        files={'app.py':'from billing import total\nvalue=total(lines, rate)',
               'billing.py':'def total(lines, rate): return sum(lines)*rate',
               'other.py':'def total(value): return value'}
        first=related_modules('app.py',files,'calculate total',cache=cache)
        self.assertTrue(first.startswith('billing.py: def total(lines, rate)'))
        files['billing.py']='def total(lines, rate, tax): return tax'
        self.assertIn('total(lines, rate, tax)',related_modules('app.py',files,'calculate total',cache=cache))
        self.assertIsNone(requested_peer('call total',first))

    def test_explicit_only(self):
        peers='logic.go: func Change(item int) bool'
        self.assertEqual(requested_peer('Use Change for this item',peers),('Change','logic.go'))
        self.assertIsNone(requested_peer('do not use Change',peers))

    def test_bounded_stitch(self):
        lines=['value_'+str(i)+' = '+str(i) for i in range(550)]
        cut='\n'.join(lines[:-1])
        draft='Plan\n```python\n'+cut+'\nval'
        for tail,success in [('\n'.join(lines[-4:]),True),('wrong seam',False)]:
            with patch('studio_agent.propose',side_effect=[draft,'Finish\n```python\n'+tail+'\n```']):
                result=parse(complete_selection(None,'task'),'')
                if success:self.assertEqual(result[1],'\n'.join(lines))
                else:self.assertIsNone(result)

    def test_same_package_is_not_an_import(self):
        from code_links import dependency_note
        files={'main.go':'package warehouse','counts.go':'package warehouse'}
        self.assertIn('no import',dependency_note(('Qty','counts.go'),'main.go',files))
        files['counts.go']='package whatever'
        self.assertNotIn('no import',dependency_note(('Qty','counts.go'),'main.go',files))

    def test_commonjs_only_when_both_files_support_it(self):
        from code_links import dependency_note
        files={'app.js':'module.exports = { list }','util.js':'module.exports={ add, parse };'}
        self.assertIn("require('./util.js')",dependency_note(('add','util.js'),'app.js',files))
        files['app.js']='export function list() {}'
        self.assertNotIn('require(',dependency_note(('add','util.js'),'app.js',files))

    def test_real_check_precedes_other_sources(self):
        from studio_agent import verification_context
        with patch('studio_agent.source',side_effect=lambda root,name:name),patch('studio_agent.git'):
            text=verification_context(None,'go test library.go related.go library_test.go','library.go')
            self.assertIn('library_test.go',text)
            self.assertNotIn('related.go',text)

    def test_unbound_callee(self):
        from code_links import shadowed_call
        self.assertIn('shadows callable',shadowed_call('def main(a):\n    clean=clean(a)'))
        for code in ['def main(clean):\n    clean=clean(4)',
                     'def main():\n    global clean\n    clean=clean(4)',
                     'def main(a):\n    clean=other(a)\n    clean=clean(a)']:
            self.assertIsNone(shadowed_call(code))

    def test_exact_bare_function_only(self):
        from studio_agent import bare_function
        original='def compute(a): pass'
        valid='def compute(a): return a+1'
        self.assertEqual(parse(bare_function(valid,original),original)[1],valid)
        for reply in [valid+'\nexecute()', 'def compute(b): return b', 'def compute(a):']:
            self.assertIsNone(bare_function(reply,original))

    def test_rename_only_local_result(self):
        from code_links import restore_callable
        code='def f(x):\n    fetch = fetch(x)\n    return "ü", fetch, fetch, "fetch"\n'
        expected='def f(x):\n    fetch_result = fetch(x)\n    return "ü", fetch_result, fetch_result, "fetch"\n'
        self.assertEqual(restore_callable(code),expected)
        for sample in [code.replace('f(x)','f(x,fetch)'),code.replace('return','return lambda:'), code.replace('fetch, fetch','fetch, fetch(x)')]:
            self.assertEqual(restore_callable(sample),sample)

class PublicModules(unittest.TestCase):
    def test_commonjs_exports(self):
        files={'lib/main.js':'','ui/index.js':'function display(rows, compact) {\n  const styles = 2;\n}\nmodule.exports = {display,};'}
        peers=related_modules('lib/main.js',files,'create server')
        self.assertIn('function display(rows, compact)',peers)
        self.assertIn('require("../ui/index.js")',peers)
        self.assertNotIn('styles',peers)
    def test_dynamic_exports_do_not_claim_known_interface(self):
        from code_links import commonjs_interface
        self.assertIsNone(commonjs_interface('main.js','mod.js','module.exports = {...dynamic}'))
