import unittest
from studio_agent import python_repair_hints
class Local(unittest.TestCase):
    def test_transform(self):
        selected='def tokens(query: str) -> int: return len(query)'
        text='def clean_markup(value: str) -> str: return value.strip()\n'+selected
        hint=python_repair_hints(selected,text,'Repair tokens counting markup')
        self.assertIn('clean_markup',hint)
        self.assertEqual('',python_repair_hints(selected,text,'Fix spacing'))
        self.assertEqual('',python_repair_hints(selected,text.replace('value: str','value: int'),'Fix markup'))
        self.assertEqual('',python_repair_hints(selected,'@decorate\n'+text,'Fix markup'))
