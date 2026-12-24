import unittest
import xml.etree.ElementTree as ET
from chord_diagram import INTERVALS,chord,render

class Keyboard(unittest.TestCase):
    def test_formulas(self):
        for symbol,names in [('Cmaj7','C E G B'),('F7','F A C E♭'),('Bbmaj7','B♭ D F A'),('Eb7','E♭ G B♭ D♭')]:
            self.assertEqual(list(chord(symbol).values()),names.split())

    def test_all_supported(self):
        for letter in 'CDEFGAB':
            for sign in ('','b','#'):
                for kind in INTERVALS:
                    symbol=letter+sign+kind
                    notes=chord(symbol)
                    self.assertTrue(all(0<=k<24 for k in notes))
                    svg=ET.fromstring(render([symbol]))
                    self.assertEqual(len(svg.findall('.//{*}g/{*}rect')),25)
                    self.assertEqual(len(svg.findall('.//{*}g/{*}text')),2+len(notes))

    def test_rejects_unsupported(self):
        for inputs in ([],['C']*9,['<script>'],['F11'],['D"*'],[None],['A'*500]):
            with self.assertRaises(ValueError): render(inputs)
