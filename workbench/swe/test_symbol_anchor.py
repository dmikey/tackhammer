from pathlib import Path
import tempfile,unittest
from symbol_anchor import declarations

class Symbols(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        (self.root/'app.py').write_text('DEFAULT_SIZES: int = 4\nclass Client:\n    def get(self): pass\n    async def refresh_token(self): pass\n')
        (self.root/'other.py').write_text('def get(): pass\n')
    def test_setting(self):
        self.assertEqual(declarations(self.root,'Adjust default DEFAULT_SIZE\nDEFAULT_SIZES is too low'),('app.py',1,1))
        self.assertIsNone(declarations(self.root,'Adjust default DEFAULT_SIZE'))
    def test_owner(self):
        self.assertEqual(declarations(self.root,'Client.get crashes'),('app.py',3,3))
        self.assertIsNone(declarations(self.root,'get crashes'))
    def test_method(self):
        self.assertEqual(declarations(self.root,'refresh_token crashes'),('app.py',4,4))
        (self.root/'second.py').write_text('def refresh_token(): pass\n')
        self.assertIsNone(declarations(self.root,'refresh_token crashes'))
    def test_exclusions(self):
        (self.root/'link.py').symlink_to(self.root/'app.py')
        (self.root/'test_client.py').write_text('DEFAULT_SIZES = 5')
        self.assertEqual(declarations(self.root,'DEFAULT_SIZES default'),('app.py',1,1))
        (self.root/'other.py').write_text('DEFAULT_SIZES = 7')
        self.assertIsNone(declarations(self.root,'DEFAULT_SIZES default'))

class LiteralEdits(unittest.TestCase):
    def test_source_preservation(self):
        from symbol_anchor import literal_proposal
        original='MAX_RETRIES: int = 2  # bounded\r\n'
        self.assertEqual(literal_proposal(original,1,'Change MAX_RETRIES to 5.'),original.replace('2','5'))
        for title in ['Set MAX_RETRIES to run()', 'Set MAX_RETRIES to 2', 'Set MAX_RETRIES to 8 # hm',
                      'Change MAX_RETRIES to "x"', 'Set OTHER_FIELD to 8','Should we change MAX_RETRIES to 5?']:
            self.assertIsNone(literal_proposal(original,1,title))

class RankingTests(unittest.TestCase):
    def test_prose_and_identifiers(self):
        from focus import functions
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'ops.py').write_text('class Matrix:\n    def add(self, x): return x\n\ndef scale(x): return x\n')
            def features(issue):
                return next(f for (p,a,b),f in functions(root,issue) if a==2)
            self.assertEqual(features('Add support for parallelism')['title_name'],0)
            self.assertEqual(features('Add values via `add`')['title_name'],1)
            self.assertEqual(features('`Matrix.add` fails for lists')['qualified'],1)

class Relationships(unittest.TestCase):
    def test_inheritance(self):
        with tempfile.TemporaryDirectory() as tmp:
            mod=Path(tmp)/'app.py'
            src='class Base:\n    def send(self): pass\nclass Sender(Base):\n'
            mod.write_text(src+'    pass\n')
            self.assertEqual(declarations(tmp,'Sender.send fails'),('app.py',2,2))
            mod.write_text(src+'    def send(self): pass\n')
            self.assertEqual(declarations(tmp,'Sender.send fails'),('app.py',4,4))

    def test_public_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            package=Path(tmp)/'src'/'toolkit'
            package.mkdir(parents=True)
            (package/'__init__.py').write_text('from .math import scale as ratio\n')
            self.assertEqual(declarations(tmp,'Extend the public API\nToolkit already exports `ratio`'),
                             ('src/toolkit/__init__.py',1,1))
            self.assertIsNone(declarations(tmp,'Extend the public API\nOther already exports `ratio`'))

    def test_lazy_public_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            package=Path(tmp)/'docsuite'
            package.mkdir()
            (package/'__init__.py').write_text('def __getattr__(key):\n    if key == "render":\n        return load()\n    raise AttributeError(key)\n')
            self.assertEqual(declarations(tmp,'Change package root\nDocsuite exposes `render`'),
                             ('docsuite/__init__.py',2,3))

class PublicAPI(unittest.TestCase):
    issue='Add a top-level client factory\nExpose a new client alongside `connect`.'
    source='def connect():\n    seconds = 1\n    return seconds\n'
    def test_incidental_change(self):
        from symbol_anchor import api_requirement
        check=api_requirement('pkg/__init__.py', self.issue, self.source)
        for extra in ['# client = 2','    def client(): pass','_client = 2', 'client: int', 'from foo import connect']:
            with self.assertRaisesRegex(ValueError,'export'):
                check(self.source.replace('1','2')+extra)
    def test_new_names(self):
        from symbol_anchor import api_requirement
        check=api_requirement('pkg/__init__.py', self.issue, self.source)
        for extra in ['client = connect','from . import client','from .impl import make as client',
                      'def __getattr__(name):\n    if name == "client": return connect']:
            check(self.source+extra)
    def test_scope(self):
        from symbol_anchor import api_requirement
        for path,title in [('pkg/main.py',self.issue),('pkg/__init__.py','Fix public API'),
                           ('pkg/__init__.py','Add documentation to public API')]:
            self.assertIsNone(api_requirement(path,title,self.source))

class PreserveInputs(unittest.TestCase):
    source = 'def handle(record):\n    item = record.copy()\n    item.code = 10\n    return item\n'

    def test_mutating_alias(self):
        from symbol_anchor import preserve_inputs
        for target in ['item.code', 'item["code"]']:
            before = self.source.replace('item.code',target)
            with self.assertRaisesRegex(ValueError,'caller'):
                preserve_inputs(before,before.replace('.copy()',''),'Use the latest value')

    def test_intentional_or_safe_alias(self):
        from symbol_anchor import preserve_inputs
        preserve_inputs(self.source,self.source.replace('.copy()',''),'Update the object in place')
        preserve_inputs(self.source,self.source.replace('.copy()','').replace('item.code = 10','v = item.code'),'Read')
        preserve_inputs(self.source,self.source.replace('record.copy()', 'other.copy()'),'Switch inputs')
        preserve_inputs(self.source,self.source.replace('record.copy()', 'record\\n    item = new()'.replace('\\n','\n')),'Refresh')

class ImportedAPI(unittest.TestCase):
    def test_reexport_alias_and_body(self):
        with tempfile.TemporaryDirectory() as t:
            pkg = Path(t)/'src'/'pkg'
            pkg.mkdir(parents=True)
            (pkg/'__init__.py').write_text('from .screen import render as display\n')
            (pkg/'screen.py').write_text('def render(data):\n    """'+'\n'*60+'"""\n    return data\n')
            (pkg/'other.py').write_text('def display(): pass')
            self.assertEqual(declarations(t,'Incorrect output\nUse `pkg.display` or `display`.'),('src/pkg/screen.py',63,63))
            (pkg/'__init__.py').write_text('from .screen import render as display\nfrom .other import display as another')
            self.assertIsNone(declarations(t,'Use `display` and `another`'))
            (pkg/'__init__.py').write_text('from third_party.screen import render as display')
            self.assertIsNone(declarations(t,'Use `display`'))


class ParameterContract(unittest.TestCase):
    def test_argument_must_affect_body(self):
        from symbol_anchor import argument_requirement
        src='def render(data):\n    return format_value(data, 1)'
        check=argument_requirement(src,'Add a precision argument to render()')
        with self.assertRaisesRegex(ValueError,'caller-controlled'):
            check(src.replace('1','3'))
        with self.assertRaisesRegex(ValueError,'caller-controlled'):
            check(src.replace('(data)', '(data, precision=1)'))
        check('def render(data, *, digits=1):\n    return format_value(data, digits)')

    def test_leave_uncertain_requests_alone(self):
        from symbol_anchor import argument_requirement
        for title in ['Add docs for the argument to render()', 'Rename the argument to render()',
                      'Add parameter to render() or load()', 'Add a parameter to other()']:
            self.assertIsNone(argument_requirement('def render(x): pass',title))
