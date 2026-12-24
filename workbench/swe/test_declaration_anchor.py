from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from repair_evidence import declaration_anchor


class Anchor(TestCase):
    def test_option_and_ambiguity(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            code='parser.add_argument(\n    "--custom-path",\n    help="folder"\n)\n'
            (root/'cli.py').write_text(code)
            (root/'test_cli.py').write_text(code)
            query='Provide a shortcut for --custom-path'
            self.assertEqual(declaration_anchor(root,query),('cli.py',1,4))
            (root/'other.py').write_text(code)
            self.assertIsNone(declaration_anchor(root,query))

    def test_sibling_config_consumer(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            code="""class FunctionPrinter:
    def display(self):
        return self.config.text_mode
    def group(self):
        for item in self.variants:
            self.write(item)
"""
            (root/'view.py').write_text(code)
            self.assertEqual(declaration_anchor(root,'text_mode ignored\ntext_mode = 1\n@variant\ndef example(): pass'),('view.py',4,6))
            self.assertIsNone(declaration_anchor(root,'text_mode ignored\ntext_mode = 1'))
