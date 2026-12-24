import unittest
from unittest.mock import patch
import recording_policy as p

class BudgetCeiling(unittest.TestCase):
    def test_ceiling_never_upgrades_or_bypasses_os(self):
        with patch.object(p.sys,'platform','darwin'), patch.object(p,'_available',return_value=8192*p.MIB):
            def pressure(name, value, *args):
                value._obj.value = self.level
                return 0
            with patch.object(p.ctypes,'CDLL') as lib:
                lib.return_value.sysctlbyname.side_effect=pressure
                for self.level, cap, expected in [(1,'1536','0.8B'),(1,'900','defer'),(1,'bad','4B'),(2,'8192','0.8B'),(4,'8192','defer')]:
                    with patch.dict(p.os.environ, TACKHAMMER_MEMORY_BUDGET_MIB=cap):
                        self.assertEqual(p.budget(True).model,expected)
