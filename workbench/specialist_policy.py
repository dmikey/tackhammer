"""Pure routing for a trusted local adapter catalog and per-task relevance scores.

The caller verifies adapter provenance, including base and tensor metadata.
The bank still checks actual projection compatibility before activation.
An empty result means use the base model, never reuse a previous activation.
"""
from collections.abc import Mapping
from pathlib import Path


def _unit(value):
    # Reject bool, non-finite values and numeric strings before doing arithmetic.
    return type(value) in (float, int) and 0 < value <= 1


def specialist_parts(phase, candidates, *, base):
    """Choose up to three adapters compatible with the strongest task match.

    Each mapping supplies path, base, targets (projection names), score
    (task relevance), weight (maximum strength) and optionally phase.
    Unlabelled entries are visual and apply only to full-page generation.
    Ties respect catalog order. Weak matches leave the base unchanged.
    """
    if not isinstance(phase, str) or not phase.strip():
        return ()
    if not isinstance(base, str) or not base.strip() or candidates is None:
        return ()
    ranked = []
    for row in candidates:
        if not isinstance(row, Mapping) or row.get('phase', 'page') != phase:
            continue
        if row.get('base') != base:
            continue
        score, weight = row.get('score'), row.get('weight')
        if not _unit(score) or score < 0.5 or not _unit(weight):
            continue
        path, targets = row.get('path'), row.get('targets')
        if not isinstance(path, (str, Path)) or not str(path).strip() or not Path(path).name or '\0' in str(path):
            continue
        if not isinstance(targets, (list, tuple, set, frozenset)) or not targets:
            continue
        if not all(isinstance(name, str) and name.strip() for name in targets):
            continue
        if score * weight > 0:
            ranked.append((score, path, frozenset(targets), score * weight))
    if not ranked:
        return ()
    ranked.sort(key=lambda item: item[0], reverse=True)
    signature = ranked[0][2]
    selected = {}
    for _, path, targets, strength in ranked:
        if targets == signature:
            selected.setdefault(Path(path), (path, strength))
            if len(selected) == 3:
                break
    # Keep each individual cap and prevent additive overdrive.
    divisor = max(1.0, sum(strength for _, strength in selected.values()))
    return tuple((path, strength / divisor) for path, strength in selected.values()
                 if strength / divisor > 0)


def page_parts(phase, candidates, *, base):
    """Guard the visual catalog even if a row is mislabeled for another phase."""
    return specialist_parts(phase, candidates, base=base) if phase == 'page' else ()
