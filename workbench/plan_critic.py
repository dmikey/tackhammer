"""Single advisory label. This adapter cannot invoke a tool or grant permission."""
# Balanced validation prior from policy_lab/calibrate_plan.py for the expanded
# Qwen3 critic. Keep label order independent of the tokenizer and dictionary.
LABEL_BIAS = dict(SCOPE=.38, EVIDENCE=-1.85, ASSUME=1.49, PASS=-.02)
MIN_CONFIDENCE = .97
LABELS = {
    'SCOPE': 'Compare the action and target to the requested outcome. Restore missing requirements.',
    'EVIDENCE': 'Specify an observable result that distinguishes success from failure.',
    'ASSUME': 'Remove unsupported assumptions about controls, identifiers, timing and dependencies.',
    'PASS': '',
}


def question(goal, proposal):
    return ('Review plan: PASS grounded, SCOPE wrong action or missing work, EVIDENCE untestable result, ASSUME invented detail. One label.\n'
            'Goal: '+goal.strip()[:500]+'\nPlan: '+proposal.strip()[:650])


def classify(model, tok, prompts):
    """Score the distinct first token of each label in one causal prefill."""
    import mlx.core as mx
    from inference.collect import encode
    labels = tuple(LABELS)
    first = [tok.encode(name, add_special_tokens=False)[0] for name in labels]
    if len(set(first)) != len(first):
        raise ValueError('Ambiguous label tokens')
    inputs = [encode(tok, q) for q in prompts]
    width = max(map(len, inputs))
    if width > 512 or len(inputs)>5:
        raise ValueError('Critique exceeds local budget')
    batch = mx.array([ids+[0]*(width-len(ids)) for ids in inputs])
    # Qwen3 ties embeddings. Project just the four verdicts at the final
    # prompt positions instead of materializing every position's vocabulary.
    if model.model_type != 'qwen3' or not model.args.tie_word_embeddings:
        raise ValueError('Expected tied Qwen3 embeddings')
    last = model.model(batch)[mx.arange(len(inputs)), mx.array([len(ids)-1 for ids in inputs])]
    logits = last @ model.model.embed_tokens(mx.array(first)).T
    bias = mx.array([LABEL_BIAS[name] for name in labels])
    probs = mx.softmax(logits.astype(mx.float32)+bias, axis=-1).tolist()
    return [(labels[row.index(max(row))],max(row)) for row in probs]


def advise(goal, items, loader, home, report):
    """Provide hints only from a reviewed, compatible adapter. No raw model text."""
    from adapter_bundle import SPECIALISTS, digest, location
    key='plan-critic'
    if key not in SPECIALISTS:
        return []
    folder=home/location(key)
    try:
        if [digest(folder/file) for file in ('adapters.safetensors','adapter_config.json')] != SPECIALISTS[key]:
            return []
        prompts=[question(goal,item['title']+'. '+item['description']) for item in items]
        model,tok=loader(True,adapter=key)
        scores=classify(model,tok,prompts)
    except (ImportError,KeyError,OSError,ValueError,RuntimeError):
        report('Plan specialist unavailable · using local review')
        return []
    report('Planning LoRA · reviewed '+str(len(scores))+' proposed steps')
    return [f'Item {i}: '+LABELS[label] for i,(label,p) in enumerate(scores,1)
            if p>=MIN_CONFIDENCE and LABELS[label]]
