import unittest
from unittest.mock import patch

import dev_controller as dc
from policies import MIB


class AdaptiveTest(unittest.TestCase):
    def test_keep_coordinates(self):
        prompt='Task\n'+'\n'.join(f'{n}|line {n}' for n in range(1,25))+'\nFeedback'
        result=dc.compress(prompt,'task',5,{15})
        self.assertEqual(len(result.splitlines()),7)
        self.assertIn('15|line 15',result.splitlines())
        self.assertTrue(result.endswith('Feedback'))

    def test_pressure_stops_before_generation(self):
        policy=dc.Adaptive([])
        with patch.object(dc,'resources',return_value=(4096*MIB,4)), patch.object(dc.LocalPolicy,'__call__') as generate:
            self.assertEqual(policy([{},dict(content='edit')]),'STOP')
            generate.assert_not_called()

    def test_tight_memory_caps_model_and_releases_prefix(self):
        policy=dc.Adaptive([])
        cache=dc.engine.prompt_prefix.prefix
        before=cache.retain_bytes
        def generate(self, messages):
            assert self.small and cache.retain_bytes==0
            return '1|return n'
        with patch.object(dc,'resources',return_value=(1600*MIB,2)), patch.object(dc.LocalPolicy,'__call__',generate):
            self.assertEqual(policy([{},dict(content='edit')]),'1|return n')
            self.assertEqual(before,cache.retain_bytes)
            self.assertEqual(policy([{},dict(content='edit')]),'STOP')
