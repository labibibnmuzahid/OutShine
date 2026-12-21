"""Three-way verdict rule of the verification oracle.

Stage 1 (exact)      : raw SHA-256, canonical SHA-256 or Merkle root already
                       registered                                  -> DUPLICATE
Stage 2 (similarity) : calibrated similarity s of the best-matching registered
                       work (code: fused winnowing score; text: regularised
                       shingle overlap; images: robust perceptual distance
                       mapped to a similarity)
                         s >= tau_dup                              -> DUPLICATE
                         tau_der <= s < tau_dup                    -> DERIVATIVE
                         s <  tau_der                              -> ORIGINAL

A DERIVATIVE work is accepted only if the creator declares the matched work
as its parent (licence-aware attribution, e.g. a fork), otherwise it is
returned to the creator.  A DUPLICATE is rejected unless the creator wins a
dispute (e.g. with earlier timestamp evidence).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Optional


class Verdict(IntEnum):
    NONE = 0
    ORIGINAL = 1
    DERIVATIVE = 2
    DUPLICATE = 3   # never written on-chain: the reveal is refused


@dataclass
class Decision:
    verdict: Verdict
    score: float
    match: Optional[int]
    reason: str


def decide(exact_match: Optional[int], best_score: float, best_match: Optional[int],
           tau_der: float, tau_dup: float, declared_parent: Optional[int] = None) -> Decision:
    if exact_match is not None:
        return Decision(Verdict.DUPLICATE, 1.0, exact_match, "exact digest already registered")
    if best_score >= tau_dup:
        return Decision(Verdict.DUPLICATE, best_score, best_match, "near-duplicate of a registered work")
    if best_score >= tau_der:
        if declared_parent is not None and declared_parent == best_match:
            return Decision(Verdict.DERIVATIVE, best_score, best_match, "derivative with declared parent")
        return Decision(Verdict.DUPLICATE, best_score, best_match, "undeclared reuse of a registered work")
    return Decision(Verdict.ORIGINAL, best_score, best_match, "no registered work above threshold")
