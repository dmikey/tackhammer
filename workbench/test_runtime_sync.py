import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sync_runtime
import telemetry


class RuntimeSync(unittest.TestCase):
    def test_research_weights_require_opt_in(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            pilot=root/'workbench'/'plans-v5'/'manifest.json'
            quantity=root/'workbench'/'quantity-v1'/'manifest.json'
            for path in [pilot,quantity]:
                path.parent.mkdir(parents=True)
                path.touch()
            for reconstruct,amount in [('0','1'),('1','0'),('1','1')]:
                with patch.dict(os.environ,TACKHAMMER_RECONSTRUCT=reconstruct,TACKHAMMER_QUANTITIES=amount):
                    files=set(sync_runtime.sources(root))
                    self.assertEqual(pilot in files,reconstruct=='1')
                    self.assertEqual(quantity in files,reconstruct==amount=='1')

    def test_drift(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'src'
            stage=Path(folder)/'runtime'
            (root/'workbench'/'swe').mkdir(parents=True)
            for file in sync_runtime.sources(root):
                file.parent.mkdir(parents=True,exist_ok=True)
                file.touch()
            (root/'run.py').write_text('prompt_size=0')
            (root/'workbench'/'telemetry.py').write_text('import run')
            sync_runtime.sync(stage,root=root)
            (stage/'run.py').write_text('usage=[0,0]')
            with self.assertRaisesRegex(RuntimeError,'run.py'):
                sync_runtime.sync(stage,root=root,verify=True)
            sync_runtime.sync(stage,root=root)
            self.assertEqual((stage/'run.py').read_text(),'prompt_size=0')

    def test_legacy_meter(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'meter.json'
            with patch.dict(os.environ,IMPULSE_STUDIO_TELEMETRY=str(target)),patch.dict(sys.modules,run=SimpleNamespace(usage=[5,1])):
                telemetry.decode_monitor('test',object())([1])
                sample=json.loads(target.read_text())
                self.assertNotIn('prompt_tokens',sample)
                self.assertEqual(sample['usage_input'],5)
                sys.modules['run'].usage=None
                telemetry.publish(stage='Decoding',bad=object())
                telemetry.publish(stage='Writing')
                self.assertEqual(json.loads(target.read_text()),{'stage':'Writing'})
                with patch.object(Path,'write_text',side_effect=OSError()):
                    telemetry.publish(stage='Saving')
                with patch.object(telemetry,'publish',side_effect=RuntimeError()):
                    telemetry.decode_monitor('test',object())([1])
                def stop(tokens):raise InterruptedError()
                with self.assertRaises(InterruptedError):
                    telemetry.decode_monitor('test',object(),stop)([1])
