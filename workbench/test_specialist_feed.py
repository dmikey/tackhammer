"""Run against a local signed release with TACKHAMMER_FEED_FIXTURE set to its directory."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import specialist_releases as packs


@unittest.skipUnless(os.environ.get('TACKHAMMER_FEED_FIXTURE'), 'Requires signed pack and installed app')
class Feed(unittest.TestCase):
    def test_verified_only(self):
        release=Path(os.environ['TACKHAMMER_FEED_FIXTURE'])
        runtime=Path.home()/'Applications/Tackhammer.app/Contents/Resources/Runtime'
        current=packs.checked(runtime)
        raw=(release/'latest.json').read_bytes()
        item=packs.verify(runtime,raw,current,{})
        altered=json.loads(raw)
        sig=altered['signature']
        altered['signature']=('B' if sig[0]=='A' else 'A')+sig[1:]
        with self.assertRaises(subprocess.CalledProcessError):
            packs.verify(runtime,json.dumps(altered).encode(),current,{})
        for other in [dict(item,serial=item['serial']+1),dict(item,sha256='0'*64)]:
            with self.assertRaises(ValueError):
                packs.verify(runtime,raw,current,{'remote':other})
        with self.assertRaises(ValueError):
            packs.verify(runtime,raw,{'compatibility':{}},{})
        def damaged(name,path,limit):
            path.write_bytes(raw if name=='latest.json' else b'broken')
        with tempfile.TemporaryDirectory() as tmp, patch.object(packs,'download',side_effect=damaged) as get:
            store=Path(tmp).resolve()
            original=packs.manage(runtime,'sync',store)
            packs.manage(runtime,'disable',store)
            packs.manage(runtime,'auto',store)
            packs.manage(runtime,'offline',store)
            get.assert_not_called()
            failed=packs.manage(runtime,'check',store)
            self.assertEqual(get.call_count,2)
            self.assertEqual(failed['active'],original['active'])
            self.assertFalse(failed['remote'])
            self.assertIn('verify',failed['notice'])
