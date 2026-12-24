"""Local matched-trial routing. Call only from trusted host verification code.

Recipe IDs must change with weights, adapter identities, or evaluation contract.
Use one Router per checkpoint and trust domain. Catalog entries have already
passed specialist policy and digest checks. For persistence, supply a private database path and a scope versioning the
trust domain, encoder and verification protocol. Recipe IDs must identify
immutable adapter revisions. Vectors are sensitive: keep the store local.
"""
from collections import OrderedDict
from functools import lru_cache
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
from math import isfinite
import numpy as np


class Router:
    def __init__(self, encoder, base, recipes, *, min_similarity=.60, capacity=512, store=None, scope=None):
        if not base or capacity < 2 or not 0 < min_similarity <= 1:
            raise ValueError("Invalid router configuration")
        self.encoder, self.base, self.threshold = encoder, base, min_similarity
        self.capacity = capacity
        self.cases = OrderedDict()
        self.recipes = {}
        for (phase, name), parts in recipes.items():
            parts = tuple(parts)
            if (not phase or not name or name == 'base' or not 1 <= len(parts) <= 3
                    or len({path for path, _ in parts}) != len(parts)
                    or any(not path or type(w) not in (float, int) or not 0 < w <= 1
                           for path, w in parts)):
                raise ValueError("Invalid trusted recipe")
            self.recipes[phase, name] = parts

        self.store = None
        if store is not None:
            if not isinstance(scope, str) or not scope.strip():
                raise ValueError("Persistent routing requires an explicit trust scope")
            self.store = Path(store)
            self.store.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            # The owning host supplies an app-private directory, never a project.
            fd = os.open(self.store, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                    raise PermissionError("Expected a private local receipt database")
            finally:
                os.close(fd)
            self.namespace = self._key([scope, base])
            self.ids = {(phase, self._key([name, [(str(path), weight) for path, weight in parts]])): name
                        for (phase, name), parts in self.recipes.items()}
            with closing(self._connect()) as db:
                db.execute("""CREATE TABLE IF NOT EXISTS phase_cases_v1 (
                    seq INTEGER PRIMARY KEY, namespace TEXT NOT NULL,
                    phase TEXT NOT NULL, case_key TEXT NOT NULL, vector BLOB NOT NULL,
                    verdicts TEXT NOT NULL, UNIQUE(namespace,phase,case_key))""")
                self._restore(db)

    @staticmethod
    def _key(value):
        return hashlib.sha256(json.dumps(value, separators=(',', ':')).encode()).hexdigest()

    def _connect(self):
        return sqlite3.connect(self.store, timeout=1)

    def _restore(self, db):
        rows = db.execute("""SELECT phase, case_key, vector, verdicts FROM phase_cases_v1
                          WHERE namespace=? ORDER BY seq DESC LIMIT ?""",
                          (self.namespace, self.capacity))
        cases = OrderedDict()
        for phase, key, blob, payload in reversed(list(rows)):
            vec = np.frombuffer(blob, dtype='<f4')
            if not np.isclose(np.linalg.norm(vec), 1):
                raise ValueError('Invalid stored vector')
            results = {}
            for identity, (passed, cost) in json.loads(payload).items():
                name = 'base' if identity == 'base' else self.ids.get((phase, identity))
                if name and type(passed) is bool and type(cost) is int and cost >= 0:
                    results[name] = (passed, cost)
            cases[self.base, phase, key] = (vec, results)
        self.cases = cases

    def _persist(self, phase, case_id, recipe_id, vec, result):
        key = self._key(case_id)
        identity = ('base' if recipe_id == 'base' else
                    self._key([recipe_id, [(str(p), w) for p, w in self.recipes[phase, recipe_id]]]))
        blob = vec.astype('<f4', copy=False).tobytes()
        with closing(self._connect()) as db:
            with db:
                db.execute('BEGIN IMMEDIATE')
                row = db.execute("""SELECT vector, verdicts FROM phase_cases_v1
                                    WHERE namespace=? AND phase=? AND case_key=?""",
                                 (self.namespace, phase, key)).fetchone()
                if row and row[0] != blob:
                    raise ValueError('Case identity reused with a different brief')
                receipts = json.loads(row[1]) if row else {}
                inserted = identity not in receipts
                if not inserted and tuple(receipts[identity]) != result:
                    raise ValueError('Conflicting verdict for completed trial')
                if inserted:
                    receipts[identity] = result
                    db.execute("""INSERT INTO phase_cases_v1(namespace,phase,case_key,vector,verdicts)
                        VALUES(?,?,?,?,?) ON CONFLICT(namespace,phase,case_key) DO UPDATE
                        SET verdicts=excluded.verdicts""",
                        (self.namespace, phase, key, blob, json.dumps(receipts)))
                    db.execute("""DELETE FROM phase_cases_v1 WHERE seq IN (
                        SELECT seq FROM phase_cases_v1 WHERE namespace=?
                        ORDER BY seq DESC LIMIT -1 OFFSET ?)""", (self.namespace, self.capacity))
            self._restore(db)
        return inserted

    def _vector(self, brief):
        if self.encoder is None or not brief.strip():
            return None
        value = np.asarray(self.encoder.encode([brief[:1600]])[0], dtype=np.float32)
        norm = float(np.linalg.norm(value))
        if value.ndim == 1 and isfinite(norm) and norm > 0:
            return value / norm

    def record(self, phase, brief, case_id, recipe_id, passed, tokens):
        """Record one finalized host verdict. Unknown outcomes are not failures."""
        if passed is None:
            return False
        if (type(passed) is not bool or type(tokens) is not int or tokens < 0
                or not case_id or not phase
                or (recipe_id != 'base' and (phase, recipe_id) not in self.recipes)):
            raise ValueError("Invalid verification receipt")
        vec = self._vector(brief)
        if vec is None:
            return False
        if self.store is not None:
            return self._persist(phase, case_id, recipe_id, vec, (passed, tokens))
        key = (self.base, phase, case_id)
        anchor, results = self.cases.get(key, (vec, {}))
        if not np.array_equal(anchor, vec):
            raise ValueError("Case identity reused with a different brief")
        result = (passed, tokens)
        if recipe_id in results:
            if results[recipe_id] != result:
                raise ValueError("Conflicting verdict for completed trial")
            return False
        results[recipe_id] = result
        self.cases[key] = (anchor, results)
        if len(self.cases) > self.capacity:
            self.cases.popitem(last=False)
        return True

    def choose_verified(self, phase, brief, blocked=(), *, min_pairs=3):
        """Select only from complete host trials on a common panel.

        Compare stacks to every individual adapter, including blocked alternatives
        as controls. Never infer a combination's quality from its constituents.
        """
        if type(min_pairs) is not int or min_pairs < 2:
            raise ValueError("Expected at least two comparisons")
        blocked=set(blocked)
        fallback=None if 'base' in blocked else ('base', ())
        vector=self._vector(brief)
        if vector is None:
            return fallback
        catalog={name:parts for (kind,name),parts in self.recipes.items() if kind==phase}
        singles={parts[0][0] for parts in catalog.values() if len(parts)==1}
        panel={name:parts for name,parts in catalog.items() if all(p in singles for p,_ in parts)}
        if not panel:
            return fallback
        matched=[]
        for (base,kind,_),(anchor,trials) in self.cases.items():
            if base!=self.base or kind!=phase or vector.shape!=anchor.shape:
                continue
            if 'base' not in trials or not panel.keys() <= trials.keys():
                continue
            similarity=float(vector @ anchor)
            if similarity >= self.threshold:
                matched.append((similarity,trials))
        if len(matched)<min_pairs:
            return fallback
        rows=sorted(matched,key=lambda row:-row[0])[:max(min_pairs,12)]
        def rank(name):
            # Use cost only on equally successful, fully metered panels.
            passed=sum(int(row[name][0]) for _,row in rows)
            weighted=sum(sim**4 for sim,row in rows if row[name][0])
            cost=sum(row[name][1] for _,row in rows) if metered else 0
            return passed,weighted,-cost
        metered=all(row[name][1]>0 for _,row in rows for name in ('base',*panel))
        baseline=rank('base')
        best=baseline
        choice=fallback
        for name,parts in sorted(panel.items(),key=lambda pair:len(pair[1])):
            if name in blocked:
                continue
            score=rank(name)
            if not score[0] or score<=best:
                continue
            if len(parts)>1:
                controls=[rank(n) for n,p in panel.items() if len(p)==1]
                if score[0]<=max([baseline[0]]+[c[0] for c in controls]):
                    continue
            best,choice=score,(name,parts)
        return choice

    def choose(self, phase, brief, blocked=()):
        """Use the nearest matched trials. Success precedes token savings."""
        blocked = set(blocked)
        fallback = None if 'base' in blocked else ('base', ())
        vec = self._vector(brief)
        if vec is None:
            return fallback
        nearby = []
        for (base, kind, _), (anchor, results) in self.cases.items():
            if base != self.base or kind != phase or 'base' not in results or anchor.shape != vec.shape:
                continue
            similarity = float(anchor @ vec)
            if similarity >= self.threshold:
                nearby.append((similarity, results))
        nearby.sort(key=lambda item: -item[0])
        best, choice = (0., 0.), fallback
        for (kind, name), parts in self.recipes.items():
            if kind != phase or name in blocked:
                continue
            gain = savings = mass = 0.
            support = successes = 0
            for similarity, trials in nearby:
                if name not in trials:
                    continue
                ok, cost = trials[name]
                base_ok, baseline = trials['base']
                weight = similarity ** 4
                successes += int(ok)
                gain += weight * (int(ok) - int(base_ok))
                mass += weight
                if ok and base_ok and baseline:
                    savings += weight * max(-1., (baseline-cost)/baseline)
                support += 1
                if support == 12:
                    break
            if support < 2:
                continue
            rank = (gain/(1+mass), savings/(1+mass))
            if choice is None and successes and gain >= 0:
                # Base stalled. An equally accurate recipe can be worth the cost.
                best, choice = rank, (name, parts)
            elif rank > best:
                best, choice = rank, (name, parts)
        return choice


def context(brief, confirmed_goal=None):
    """Pass a goal only for a verified continuation in the same session."""
    delta=brief.strip()[:800]
    goal=(confirmed_goal or '').strip()[:800]
    return goal+'\n'+delta if goal and goal!=delta else delta


@lru_cache(maxsize=1)
def _weights():
    with np.load(Path(__file__).with_name('engineering_phase.npz'),allow_pickle=False) as model:
        return model['labels'],model['w']


def predict_phase(encoder, brief, confirmed_goal=None):
    """Advisory only. Never authorize a tool or override a known execution phase."""
    if not brief.strip() or encoder is None:
        return None
    try:
        labels,w=_weights()
        # Prefer a clear change of intent over the prior phase. Only fall back
        # to the compact goal for a confirmed continuation with an unclear delta.
        for text in dict.fromkeys([context(brief),context(brief,confirmed_goal)]):
            scores=encoder.encode([text])[0] @ w
            best,second=scores.argsort()[-2:][::-1]
            if np.isfinite(scores).all() and scores[best]-scores[second]>=.15:
                return str(labels[best])
    except (OSError,ValueError,KeyError,IndexError):
        return None
    return None


def technical_phase(brief, recent=None):
    """Select answer expertise only. Never grant authority to execute a task."""
    import re
    from project_creation import LANG
    from vectors import encoder
    from stack_guides import guidance
    def evidence(text):
        return (any(len(m[0])>2 and m[0].lower() not in {'rust','swift','node'} for m in LANG.finditer(text))
                or bool(guidance(text)) or bool(re.search(r'```|\b\w+\.\w+\(',text)))
    from expertise import predict_domain
    goal=None
    explicit=evidence(brief)
    if not explicit and recent and re.search(r'(?i)\b(it|these|this|that|same|them|instead|still)\b',brief):
        prior=recent.get('user') or recent.get('instruction') or ''
        if isinstance(prior,str) and evidence(prior):
            goal=prior
    model=encoder()
    # Without stack evidence, require a much wider domain margin. A phase
    # like "repair" alone can equally well describe editing prose.
    if not explicit and not goal:
        if predict_domain(model,brief,margin=.65)!='engineering':
            return None
        return predict_phase(model,brief) or 'engineering'
    phase=predict_phase(model,brief,goal)
    if phase:
        return phase
    return 'engineering' if predict_domain(model,brief,goal)=='engineering' else None


def answer_contract(prompt, recent):
    """Preserve the referent for a technical revision without replaying old instructions."""
    import re
    if not recent or recent.get('outcome')=='needs-work':
        return ''
    prior=recent.get('user')
    if not isinstance(prior,str) or not prior.strip() or prior.strip()==prompt.strip():
        return ''
    if not re.search(r"(?i)\b(it|them|those|these|this|that|same|instead|still|previous|above|earlier)\b",prompt):
        return ''
    import json
    return ('\n\nEarlier question for reference only: '+json.dumps(prior[:400],ensure_ascii=False)+
            '\nResolve references from that question. The latest request controls. '
            'Check a counterexample for every required behavior, including what must stay and what must change. '
            'Discard any solution that violates one. Give only the requested answer.')
