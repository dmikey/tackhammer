"""Fit a small additive label prior on balanced validation scenarios only."""
from pathlib import Path
import numpy as np
import sys


def softmax(scores):
    e=np.exp(scores-scores.max(axis=1,keepdims=True))
    return e/e.sum(axis=1,keepdims=True)


def calibrate(scores):
    # Correct systematic preference for particular label tokens. All classes
    # are equally represented by design. No access to individual target labels.
    bias=np.zeros(scores.shape[1])
    for _ in range(50):
        bias-=np.log(softmax(scores+bias).mean(axis=0)*len(bias))
        bias-=bias.mean()
    return np.round(bias,2)


def measure(path):
    z=np.load(path)
    scores,extra,labels=z['scores'],z['extra'],z['labels']
    offsets=calibrate(scores)
    for bias in (np.zeros(4),offsets):
        p=softmax(scores+bias)
        guess=p.argmax(axis=1)
        hits=guess==labels
        hints=(p.max(axis=1)>=.97)&(guess!=3)
        print(path.stem,bias,hits.sum(),hits[~extra].sum(),hits[extra].sum(),hits[hints].sum(),hints.sum())


if __name__=='__main__':
    for file in sorted(Path(sys.argv[1]).glob('mix*.npz')):
        measure(file)
