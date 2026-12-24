"""Train a constrained research adapter with a separate teacher validation set."""
from pathlib import Path
import argparse
import json
import numpy as np
import mlx.core as mx
from mlx_lm import load
from research_head import ACTIONS, features, fit

def augment(root, checkpoint, prior, teachers, train_weight=2, validation_weight=9, finish_penalty=0.):
    data = dict(np.load(prior/'features.npz'))
    seen = set(s.casefold() for s in data['text'])
    model, tok = load(checkpoint)
    letters = 'ABCDEFGHIJ'
    mapping = ' '.join(k+'='+a for k,a in zip(letters,ACTIONS))
    keys = [tok.encode(k,add_special_tokens=False)[0] for k in letters]
    lm = model.language_model
    project = lm.model.embed_tokens.as_linear if lm.args.tie_word_embeddings else lm.lm_head
    rows = []
    for teacher in teachers:
        payload = json.loads(teacher.read_text())
        for label in ACTIONS:
            assert len(payload[label]) == 6
            for index, state in enumerate(payload[label]):
                assert isinstance(state,str) and 15 <= len(state) <= 600 and state.casefold() not in seen
                seen.add(state.casefold())
                rows.append(dict(teacher=teacher.stem,action=label,state=state,valid=index==5))
    (root/'examples.json').write_text(json.dumps(rows,indent=2))
    h = np.stack([features(model,tok,[dict(role='system',content='Choose the best next action. Reply with one letter. '+mapping),dict(role='user',content=r['state'])]) for r in rows])
    raw = np.asarray(project(mx.array(h))[:,keys].astype(mx.float32))
    valid = np.array([r['valid'] for r in rows])
    y = np.array([ACTIONS.index(r['action']) for r in rows])
    # Give diverse states less total weight than the templated states.
    for key, values in [('x',h),('base',raw),('y',y)]:
        data[key] = np.concatenate([data[key]]+[values[~valid]]*train_weight)
    for key, values in [("v",h),("w",y),("val",raw)]:
        data[key] = np.concatenate([data[key]]+[values[valid]]*validation_weight)
    np.savez(root/'features.npz',**data)
    fit(root,finish_penalty)
    for target in (prior,root):
        p = np.load(target/'research-head.npz')
        score = raw-p['bias']+(h-p['mean'])/p['scale']@p['a']@p['b']
        print(target.name,'teacher validation',sum(score[valid].argmax(1)==y[valid]),'/',sum(valid))

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('checkpoint')
    parser.add_argument('prior', type=Path)
    parser.add_argument('teachers', type=Path, nargs='+')
    parser.add_argument('--train-weight', type=int, default=2, choices=range(1, 11))
    parser.add_argument('--validation-weight', type=int, default=9, choices=range(1, 11))
    parser.add_argument("--finish-penalty", type=float, default=0.)
    args = parser.parse_args()
    augment(args.root, args.checkpoint, args.prior, args.teachers, args.train_weight, args.validation_weight, args.finish_penalty)
