"""Stage or verify the same runtime sources on clean and incremental builds."""
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
import argparse
import os

ROOT = Path(__file__).resolve().parents[1]


def sources(root):
    for name in ('__init__.py','reference.py','retrieve.py','build.py','facts.tsv'):
        yield root/'workbench'/'trivia'/name
    yield root/'workbench'/'engineering_phase.npz'
    yield root/'workbench'/'route_delta.npz'
    yield root/'workbench'/'action_judge.npz'
    for name in ('adapter_config.json','adapters.safetensors'):
        adapter=root/'workbench'/'lora-q35-judgment'/'adapter'/name
        if adapter.is_file():yield adapter
    transitions=root/'workbench'/'transition-head.npz'
    if transitions.is_file():yield transitions
    if os.environ.get('TACKHAMMER_VERIFIED_PLAN')=='1':
        yield root/'workbench'/'operation-head.npz'
        yield root/'workbench'/'event-head.npz'
    # Research weights are excluded from ordinary builds until native acceptance.
    if os.environ.get('TACKHAMMER_RECONSTRUCT')=='1':
        linkage=root/'workbench'/'reconstruction-link.npz'
        if linkage.is_file():yield linkage
        pilot=root/'workbench'/'plans-v5'
        if (pilot/'manifest.json').is_file():
            for name in ('manifest.json','adapter_config.json','adapters.safetensors','mix.json'):
                yield pilot/name
            if (pilot/'demos.npz').is_file():yield pilot/'demos.npz'
        quantity=root/'workbench'/'quantity-v1'
        if os.environ.get('TACKHAMMER_QUANTITIES')=='1' and (quantity/'manifest.json').is_file():
            for name in ('manifest.json','adapter_config.json','adapters.safetensors'):
                yield quantity/name
    plans=root/'workbench'/'plans-v3'
    if (plans/'manifest.json').is_file():
        for name in ('manifest.json','adapter_config.json','adapters.safetensors'):
            yield plans/name
    execution=root/'workbench'/'execution-v2'
    if (execution/'manifest.json').is_file():
        yield execution/'manifest.json'
        for layer in ('solve','review'):
            for filename in ('adapter_config.json','adapters.safetensors'):
                yield execution/layer/filename
    yield root/'workbench'/'expertise.npz'
    for folder in (root, root/'workbench', root/'inference', root/'exact-edit'):
        for pattern in ('*.py', '*.json', '*-cost.jsonl'):
            for path in sorted(folder.glob(pattern)):
                if path.name != 'coding-model.json' and not path.name.startswith('browser-test'):
                    yield path
    for name in ('stage.html','action.js','arcade.js','probe.js','three.min.js','THREE-LICENSE.txt'):
        yield root/'workbench'/'games'/name
    for name in ('adapter_config.json','adapters.safetensors'):
        yield root/'workbench'/'design-v1'/name
        yield root/'workbench'/'game-v1'/name
        yield root/'workbench'/'game-code-v1'/name
        yield root/'workbench'/'game-art-v1'/name
    from repair_advisor import DIGESTS, PACKAGE, MULTILINGUAL
    for name in DIGESTS:
        yield root/PACKAGE/name
        yield root/MULTILINGUAL/name
    for name in ('residual_head.py','observation_gate.py','clean_context.py','attached.py','evidence_edits.py','train_repairs.py','mutations.py','router.json','locate.py','recovery.py','focus.py','intent_expression.py','repair_route.py'):
        yield root/'workbench'/'swe'/name


def sync(stage, *, verify=False, root=ROOT):
    files = [(src, stage/src.relative_to(root)) for src in sources(root)]
    if not verify:
        for src, dst in files:
            if not dst.is_file() or src.read_bytes() != dst.read_bytes():
                dst.parent.mkdir(parents=True, exist_ok=True)
                # Replace the staged entry atomically, even on a cloned app.
                with TemporaryDirectory(dir=dst.parent) as folder:
                    fresh=Path(folder)/dst.name
                    copy2(src,fresh)
                    fresh.replace(dst)
    drift = [str(src.relative_to(root)) for src,dst in files
             if not dst.is_file() or src.read_bytes() != dst.read_bytes()]
    if drift:
        raise RuntimeError('Stale runtime files: '+', '.join(drift))
    return len(files)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', type=Path)
    parser.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    print('Verified',sync(args.runtime,verify=args.verify),'runtime files')
