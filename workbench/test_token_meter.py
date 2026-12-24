"""Run against a bundled runtime with MLX and its pinned local weights."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import engine
import run
import telemetry


class TokenMeter(unittest.TestCase):
    def test_live_usage_and_interruption(self):
        saved=run.usage.copy()
        self.addCleanup(run.usage.__setitem__,slice(None),saved)
        self.addCleanup(setattr,run,'prompt_size',run.prompt_size)
        self.addCleanup(engine.release_model)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'meter.json'
            with patch.dict(os.environ,IMPULSE_STUDIO_TELEMETRY=str(path)):
                for hybrid in (False,True):
                    if hybrid and not engine.coding_path(True):
                        self.skipTest('Needs bundled Qwen3.5')
                    model,tok=engine.resident(True,coding=hybrid)
                    run.usage[:]=[0,0]
                    for stop in (False,True):
                        report=telemetry.decode_monitor('test',run.mx)
                        previous=run.usage.copy()
                        samples=[]
                        def observe(tokens):
                            report(tokens)
                            sample=json.loads(path.read_text())
                            samples.append(sample)
                            if stop:
                                raise InterruptedError()
                        def generate():
                            return run.generate(model,tok,'Count slowly from one to ten.','stream',8,emit=observe)
                        if stop:
                            with self.assertRaises(InterruptedError):
                                generate()
                        else:
                            result=generate()
                            self.assertEqual(run.usage,[result['prompt'],len(result['ids'])])
                        first=samples[0]
                        self.assertEqual(first['usage_input'],previous[0]+first['prompt_tokens'])
                        self.assertEqual(first['usage_output'],previous[1]+first['tokens'])
                        telemetry.publish(stage='Checking result')
                        snapshot=json.loads(path.read_text())
                        self.assertEqual([snapshot['usage_input'],snapshot['usage_output']],run.usage)
                        print('Hybrid' if hybrid else 'Lite','stopped' if stop else 'completed',run.usage,flush=True)
                    engine.release_model()
