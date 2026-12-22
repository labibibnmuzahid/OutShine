"""Verifier node: when may an honest verifier sign?

The rules implement the contest window of the registration protocol.  With c
committed in block b and a window of D blocks, an honest verifier

* checks the opening of c on the ledger before it looks at the project;
* evaluates the project only at a snapshot block >= b + D, by which time the
  submission of any honest creator who committed earlier has arrived;
* compares it, in one test, with the registered works, with every pending
  submission that was committed earlier (ties are broken by the commitment
  value) and with every work it has signed that may still be registered;
* signs nothing if the submission substantially reproduces one of them without
  declaring it as its parent;
* asks for a human review before it signs a work that would move the decision
  boundary, i.e. that is closer to calibration projects than chance allows.

A work that declares a parent is compared with all other works without the
fingerprints it shares with that parent.  Two forks of one project therefore do
not conflict merely because both contain the parent's code, whereas a fork that
also reproduces a third work is still rejected.

A verifier forgets what it signed once the work is registered or its attestation
has expired, and a pending submission once it is registered, rejected or older
than the window plus the validity of an attestation, so an abandoned commitment
cannot block later works for ever.

With a threshold t > 2m/3 and fewer than m/3 corrupt verifiers, two
conflicting works can then never both be registered, and a work derived from
an honest creator's submission can never overtake it (formal/Registration.tla).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

from .decision import Verdict
from .engine import Match, Pooled, ProjectIndex


@dataclass
class Submission:
    commitment: bytes
    creator: str
    root: bytes
    sketch: Pooled
    parent: Optional[int] = None            # registered project declared as the parent
    block: int = 0                          # block of the commitment, read from the ledger

    def order(self) -> tuple[int, bytes]:
        return self.block, self.commitment


@dataclass
class Registry:
    """The oracle state that honest verifiers derive from the ledger (shared read-only by simulated nodes)."""
    index: ProjectIndex
    roots: dict[bytes, int] = field(default_factory=dict)

    def add(self, root: bytes, sketch: Pooled) -> int:
        self.roots[root] = i = self.index.add(sketch)
        return i


@dataclass
class Decision:
    verdict: Verdict
    reason: str
    match: Optional[Match] = None
    review: tuple = ()                      # calibration projects that the work would push over the boundary


@dataclass
class VerifierNode:
    registry: Registry
    window: int
    commit_block: Callable[[bytes], int]    # ledger view: block of a commitment, 0 if unknown
    validity: int = 200                     # blocks for which an attestation can be used
    check_pending: bool = True              # False reproduces the first version of the protocol
    pending: dict[bytes, Submission] = field(default_factory=dict)
    signed: dict[bytes, tuple[Submission, int]] = field(default_factory=dict)     # with the snapshot block
    cleared: set[bytes] = field(default_factory=set)                              # commitments released by a review

    def receive(self, sub: Submission) -> bool:
        b = self.commit_block(sub.commitment)
        if b == 0:
            return False                    # nothing is evaluated before it is committed
        sub.block = b
        self.pending[sub.commitment] = sub
        return True

    def forget(self, height: int) -> None:
        done = self.registry.roots
        self.signed = {c: (s, h) for c, (s, h) in self.signed.items() if s.root not in done and height <= h + self.validity}
        self.pending = {c: s for c, s in self.pending.items() if s.root not in done and height <= s.block + self.window + self.validity}

    def rivals(self, sub: Submission) -> list[Submission]:
        """Works that are not registered yet but take precedence over sub."""
        if not self.check_pending:
            return []
        out = {c: s for c, s in self.pending.items() if s.order() < sub.order()}
        out.update({c: s for c, (s, _) in self.signed.items() if c != sub.commitment})
        return list(out.values())

    def novel(self, sub: Submission) -> Pooled:
        """The submission without what it shares with its declared parent."""
        if sub.parent is None:
            return sub.sketch
        parent = self.registry.index.projects[sub.parent]
        return {v: np.setdiff1d(s, parent[v], assume_unique=True) for v, s in sub.sketch.items()}

    def lifted(self, own: Pooled) -> tuple:
        return tuple(int(i) for i in self.registry.index.calibration.lifted(own))

    def judge(self, sub: Submission, height: int) -> Decision:
        r = self.registry
        if height < sub.block + self.window:
            return Decision(Verdict.NONE, "contest window open")
        if sub.root in r.roots:
            return Decision(Verdict.DUPLICATE, "root already registered", Match(r.roots[sub.root], None, 0.0, {}))
        self.forget(height)
        rivals = self.rivals(sub)
        if any(o.root == sub.root for o in rivals) or any(s.root == sub.root and c != sub.commitment for c, (s, _) in self.signed.items()):
            return Decision(Verdict.DUPLICATE, "same root as an earlier work")
        own = self.novel(sub)
        m = r.index.evaluate(own, [o.sketch for o in rivals])
        if r.index.flagged(m):
            return Decision(Verdict.DUPLICATE, "reproduces a registered work" if m.project is not None else "reproduces an earlier commitment", m)
        touched = () if sub.commitment in self.cleared else self.lifted(own)
        if touched:
            return Decision(Verdict.NONE, "needs a review", m, touched)
        if sub.parent is not None and r.index.flagged(r.index.compare(sub.sketch, r.index.projects[sub.parent])):
            return Decision(Verdict.DERIVATIVE, "derivative with declared parent", Match(sub.parent, None, 0.0, {}))
        return Decision(Verdict.ORIGINAL, "no other work above threshold", m)

    def sign(self, sub: Submission, height: int) -> Decision:
        d = self.judge(sub, height)
        if d.verdict in (Verdict.ORIGINAL, Verdict.DERIVATIVE):
            self.signed[sub.commitment] = (sub, height)
        elif d.verdict == Verdict.DUPLICATE:
            self.pending.pop(sub.commitment, None)
        return d
