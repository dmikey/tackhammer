import unittest
from studio_agent import numeric_return_candidates as variants
class NumericTests(unittest.TestCase):
    def test_unrelated_names(self):
        self.assertIn('return cost / (units + 1);',list(variants('return cost / units;')))
        self.assertIn('return Math.max(tax, base);',list(variants('return Math.min(tax, base);')))
        self.assertIn('return samples[3];',list(variants('return samples[4];')))
    def test_no_side_effects(self):
        for src in ['// return a / b;', '/*\nreturn a / b;\n*/', 'return "a / b";','return arr[i++];','update(x / n);','return total / size; // untouched']:
            self.assertEqual(list(variants(src)),[])
    def test_sequence(self):
        src='return parts = decode(blob), parts[3];'
        self.assertIn('return parts = decode(blob), parts[2];',list(variants(src)))
        self.assertFalse(list(variants('return x = a[1];')))
