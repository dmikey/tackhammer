from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import subprocess
import update_local as installer


class LaunchTests(TestCase):
    @patch('update_local.subprocess.run')
    def test_no_ui_or_models(self, run):
        run.return_value.stdout = 'Tackhammer ready\n'
        installer.preflight(Path('Test.app'))
        run.assert_called_once_with([Path('Test.app/Contents/MacOS/Tackhammer'), '--preflight-launch'],
                                    check=True, capture_output=True, text=True, timeout=180)

    @patch('update_local.subprocess.run')
    def test_missing_marker_fails(self, run):
        run.return_value.stdout = ''
        with self.assertRaises(RuntimeError):
            installer.preflight(Path('Test.app'))

    def test_timeout_rolls_back_only_our_install(self):
        for on_disk, swaps in [('new', 2), ('external', 1)]:
            with self.subTest(on_disk=on_disk), patch.object(installer, 'APP') as app, \
                 patch.object(installer, 'TemporaryDirectory') as folder, \
                 patch.object(installer, 'identity', side_effect=['old','new','old',on_disk]), \
                 patch.object(installer, 'publish') as publish, \
                 patch.object(installer, 'preflight', side_effect=subprocess.TimeoutExpired('test', 180)), \
                 patch('update_local.subprocess.run'):
                app.name = 'Test.app'
                folder.return_value.__enter__.return_value = 'test'
                with self.assertRaises(subprocess.TimeoutExpired):
                    installer.update()
                self.assertEqual(publish.call_count, swaps)
                if swaps == 2:
                    publish.assert_called_with(Path('test/Test.app'),app,'new')
