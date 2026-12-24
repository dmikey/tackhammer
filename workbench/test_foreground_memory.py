from unittest import TestCase
from unittest.mock import patch
import recording_policy as policy
import turn_policy as routing


class Host:
    pressure=1
    status=0
    def sysctlbyname(self,key,target,*args):
        target._obj.value=self.pressure
        return self.status


class ForegroundMemory(TestCase):
    def setUp(self):
        self.host=Host()
        self.turn=dict(_interactive=True,mode='Automatic',operation='chat')
        self.enterContext(patch.object(policy.sys,'platform','darwin'))
        self.enterContext(patch.object(policy.ctypes,'CDLL',return_value=self.host))
        self.room=self.enterContext(patch.object(policy,'_host_headroom',return_value=1250*policy.MIB))
        self.enterContext(patch.object(routing,'compact_host',return_value=True))
        self.enterContext(patch.dict(policy.os.environ,TACKHAMMER_MEMORY_BUDGET_MIB='',TACKHAMMER_MEMORY_CEILING_FILE=''))

    def test_foreground_reuses_both_sizes(self):
        for level in (1,2):
            self.host.pressure=level
            for op in ('chat','side'):
                q=dict(self.turn,operation=op)
                self.assertFalse(routing.budget(q,resident_bytes=2400*policy.MIB).lean)
                self.assertTrue(policy.admits_middle(q,resident_bytes=1200*policy.MIB))
                self.assertTrue(routing.budget(q).lean)
                self.assertFalse(policy.admits_middle(q))

    def test_pressure_cannot_start_large_model(self):
        self.room.return_value=8192*policy.MIB
        self.assertFalse(routing.budget(self.turn).lean)
        self.host.pressure=2
        self.assertTrue(routing.budget(self.turn).lean)
        self.assertFalse(policy.admits_middle(self.turn))
        self.host.status=1
        self.assertTrue(routing.budget(self.turn,resident_bytes=2048*policy.MIB).lean)

    def test_critical_or_missing_space(self):
        for level,mib in ((4,5000),(1,500),(2,0)):
            self.host.pressure=level
            self.room.return_value=mib*policy.MIB
            self.assertTrue(routing.budget(self.turn,resident_bytes=2400*policy.MIB).defer)
            self.assertFalse(policy.admits_middle(self.turn,resident_bytes=1280*policy.MIB))

    def test_opt_out_and_background(self):
        for extra in [dict(scheduled_delivery=True),dict(conserve_energy=True),dict(operation='artifact'),dict(_interactive=False)]:
            q=dict(self.turn,**extra)
            self.assertTrue(routing.budget(q,resident_bytes=2400*policy.MIB).lean)
            self.assertFalse(policy.admits_middle(q,resident_bytes=1280*policy.MIB))

    def test_ceiling_still_wins(self):
        with patch.dict(policy.os.environ,TACKHAMMER_MEMORY_BUDGET_MIB='1800'):
            self.assertTrue(routing.budget(self.turn,resident_bytes=2400*policy.MIB).lean)
            self.assertFalse(policy.admits_middle(self.turn,resident_bytes=1280*policy.MIB))
