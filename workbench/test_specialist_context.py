from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
import creative_layers
import offline_library
import polyglot_line as line

class SpecialistContext(unittest.TestCase):
    def test_target(self):
        for ext in ('js','ts','go','sol','rs','java','c','cpp','cs','py'):
            source='  return total / factor;\r\n'
            self.assertEqual(line.locate(source,'Line 1: multiply','test.'+ext)[2],0)
            self.assertFalse(line.locate(source,'Multiply it','test.'+ext))
        self.assertFalse(line.locate(source,'Line 1: multiply','test.txt'))
        self.assertFalse(line.locate(source*2,'Fix `return total / factor;`','test.ts'))

    def test_check(self):
        self.assertTrue(line.checked('return total / factor;', 'return total * factor;'))
        self.assertTrue(line.checked('require(total > minimum);','require(total >= minimum);'))
        for result in ['rate minimum','rate >= other','rate >= minimum;','rate <= minimum','rate >= minimum\nrun()']:
            self.assertFalse(line.checked('rate > minimum',result))

    def test_creative(self):
        self.assertEqual(creative_layers.choose(False,['writing'],{},[]),'voice')
        for small in (True,False):
            for domains in ([],['dialogue'],['humor']):
                self.assertEqual(creative_layers.choose(small,domains,{},[]),'voice')
            for fields in (dict(creative_enabled=False),dict(instruction='/status'),dict(handoffs=['task']),dict(pdf_pages=[])):
                self.assertIsNone(creative_layers.choose(small,['dialogue'],fields,[]))
            self.assertIsNone(creative_layers.choose(small,[],{},['source']))
        self.assertIsNone(creative_layers.choose(False,['writing','coding'],{},[]))
        self.assertEqual(creative_layers.choose(True,[],dict(instruction='Which colors?',image_notes='Measured mean sRGB #222222'),[]),'palette')

    def test_ambiguity(self):
        from vectors import encoder
        if not encoder(): self.skipTest('requires local embeddings')
        with TemporaryDirectory() as folder:
            db=Path(folder)/'test.sqlite'
            with sqlite3.connect(db) as conn:
                conn.execute('create table pages(title text,body text)')
                conn.executemany('insert into pages values (?,?)',[
                    ('Mercury','Planet in the solar system orbiting the sun'),
                    ('Mercury (element)','Chemical element and liquid metal used in thermometers')])
            def title(text,prior=''):
                return [r[0] for r in offline_library.lookup(text,db,[dict(user=prior)])]
            self.assertFalse(title('What is Mercury?'))
            self.assertFalse(title('Write a joke about Mercury','solar system'))
            self.assertEqual(title('What is Mercury?','What planets orbit the sun in the solar system?'),['Mercury'])
            self.assertEqual(title('Help me understand Mercury','chemical elements and liquid metals'),['Mercury (element)'])
