import unittest
from unittest.mock import patch
import engine
import repair_advisor

class AdvisorResidency(unittest.TestCase):
    def test_active_models_are_preserved(self):
        for small, folder, adapter in [(False, 'model', None),
                                       (True, 'model-q35/0.8B', None),
                                       (True, 'model-fast', 'line')]:
            with self.subTest(folder=folder), patch.multiple(
                    engine, active_runtime=object(), active_checkpoint=small,
                    active_directory=engine.HOME/folder, active_adapter=adapter), \
                    patch.object(engine, 'resident') as load, \
                    patch.object(repair_advisor, 'verify') as verify:
                self.assertEqual(repair_advisor.advise('test.py', 'fix', 'x', self.fail), '')
                load.assert_not_called()
                verify.assert_not_called()
