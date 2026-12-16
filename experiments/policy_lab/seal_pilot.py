"""Bind local candidates to the exact checkpoint, evaluated weights and inference config."""
from pathlib import Path
import json
import sys
from adapter_bundle import digest, PILOTS


def seal(folder):
    edits=json.loads((folder/'edits.json').read_text())
    proof={}
    for key,base in PILOTS.items():
        if key in ('dialogue','dialogue4'):
            result=json.loads((folder/('small.json' if key=='dialogue' else 'large.json')).read_text())
            base_hash=result['base']
            weights=result['adapter']
        else:
            base_hash=edits['base']
            weights=edits['domains'][key]['expanded']['sha256']
        directory=folder/key/'adapter'
        if digest(directory/'adapters.safetensors')!=weights:
            raise ValueError(key)
        proof[key]=dict(base=base,base_sha256=base_hash,weights=weights,
                        config=digest(directory/'adapter_config.json'))
    (folder/'pilot.json').write_text(json.dumps(proof,indent=2))


if __name__=='__main__':
    seal(Path(sys.argv[1]))
