"""One bounded, advisory Qwen3 pass. Only fixed strategy hints reach the editor."""
import hashlib
from pathlib import Path
from functools import lru_cache

PACKAGE = Path('experiments/policy_lab/repair-contrast/residual-0.125')
DIGESTS = {
    'classifier.json': 'c8916c0c5e9c2d112a0828f5d4b9a16f1285b4c36be007e37a16513cc0f58292',
    'observation.json': 'b8a2fef40fe0a70428aa3ae1c23684693888e9380d5049698d5c2f778f608b7f',
    'repair_head.npz': '64ce07f4d16dc4952601b012c0be65631aed8e8629f2d93b4d17ad9624d74be6',
    'adapters.safetensors': '02e2c971744e312d22e411fc27653d51126610c83779eb99e84e89c2eb442ad1',
    'adapter_config.json': 'eb786b08b80c779653ce3ed0450ed7918be6c31e340336b26843e4eaec0a3983',
}
MULTILINGUAL = Path('experiments/policy_lab/repair-polyglot/trained')
POLY_DIGESTS = {**DIGESTS, 'adapters.safetensors': '97dd13ecdf40a86e4e4e2f595e98c3426bdd01464c0f5ad2b3305e1023552b07'}
HINTS = {
    'guard': 'Check the condition at the boundary and preserve valid neighboring inputs.',
    'callee': 'Trace the called function and its arguments before changing the caller.',
    'siblings': 'Compare related implementations for a missing shared behavior.',
    'protocol': 'Check the expected interface and operand types against the implementation.',
    'abstain': '',
}

@lru_cache(maxsize=8)
def _verify(path, identity, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
        raise ValueError('Repair package mismatch')

def verify(folder):
    digests = POLY_DIGESTS if folder.parts[-2:]==MULTILINGUAL.parts[-2:] else DIGESTS
    for name, expected in digests.items():
        path=folder/name
        st=path.stat()
        _verify(path,(st.st_dev,st.st_ino,st.st_size,st.st_ctime_ns),expected)

def classify(path, task, evidence, progress):
    import engine
    # A hint must never displace an active coding model or adapter.
    if engine.active_runtime is not None and (
            engine.active_checkpoint is not True or engine.active_adapter is not None
            or engine.active_directory != engine.model_location(engine.HOME, 'model-fast')):
        return None
    from polyglot_line import language_for
    language=language_for(path)
    if not language: return None
    poly=language!='Python'
    folder=engine.HOME/(MULTILINGUAL if poly else PACKAGE)
    try:
        verify(folder)
        from swe.residual_head import predict
        from swe.observation_gate import apply
        from swe.clean_context import compact
        report=compact(f'Issue: {task[:200]}\nEvidence: {path[-60:]} {evidence.strip()[:210]}')
        model,tok=engine.resident(True,adapter='repair-multilingual' if poly else 'repair-contrast')
        try:
            if engine.active_bank.active!=folder or not engine.active_bank.original:
                raise ValueError('Inactive repair adapter')
            label=apply(predict(model,tok,report,folder/'repair_head.npz'),report,folder)
            if label not in HINTS:raise ValueError('Unknown strategy')
        finally:
            engine.resident(True)
    except (ImportError,ValueError,KeyError,RuntimeError,OSError):
        progress('Repair specialist unavailable · using standard editor')
        return None
    progress('Qwen3 repair LoRA · '+(language+' · ' if poly else '')+(label if label!='abstain' else 'no recommendation'))
    return label

def advise(path, task, evidence, progress):
    return HINTS.get(classify(path,task,evidence,progress),'')
