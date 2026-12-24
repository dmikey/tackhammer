from unittest import TestCase
from unittest.mock import Mock
from contrast_retry import review_scope

class SharedInput(TestCase):
    def test_candidate_review(self):
        src="if brief:\n    show(value)\nelse:\n    render(value)\n"
        candidate=src.replace("render(value)","render(value.strip())")
        for result in ('LOCAL','BOTH','unknown'):
            judge=Mock(return_value=result)
            actual=review_scope(src,candidate,'trim spaces',src,1,4,judge)
            self.assertEqual(actual,('value = value.strip()\n'+src) if result=='BOTH' else candidate)
            judge.assert_called_once()

    def test_unrelated_branch(self):
        src="if brief:\n    show(alt)\nelse:\n    render(value)\n"
        candidate=src.replace("render(value)","render(value.strip())")
        judge=Mock()
        self.assertEqual(review_scope(src,candidate,'trim',src,1,4,judge),candidate)
        judge.assert_not_called()

class Normalization(TestCase):
    def test_consumer_proof(self):
        from contrast_retry import duplicates_normalization as same
        definition="unmark = re.compile('~(.)')"
        usage=r"""if self.config.strip_marker:
    return unmark.sub(r'\1', fragment)
else:"""
        self.assertTrue(same("item.replace('~x','x')",usage,definition))
        self.assertFalse(same("item.replace('x','~x')",usage,definition))
        self.assertFalse(same("item.replace('~x','x')",usage,"unmark = re.compile('!(.)')"))

    def test_flag_in_production_source_only(self):
        import tempfile
        from pathlib import Path
        from contrast_retry import mode_guard
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            text="""add_config_value('decode_prefix', False, 'env')
if self.config.decode_prefix:
    return data.replace('~t','t')
"""
            (root/'tests').mkdir()
            (root/'tests'/'examples.py').write_text(text)
            args=(root,'prefix appears twice','if self.config.format:',"v.replace('~t','t')",Mock())
            self.assertIsNone(mode_guard(*args))
            (root/'render.py').write_text(text)
            self.assertEqual(mode_guard(*args),"not getattr(self.config, 'decode_prefix', False)")
            args[-1].assert_not_called()
