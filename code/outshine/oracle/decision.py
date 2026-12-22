"""Verdicts of the verification oracle.

ORIGINAL    no registered or earlier pending work is substantially reproduced
DERIVATIVE  the work reproduces a registered work that the creator declared as its parent (e.g. a fork)
DUPLICATE   the work reproduces another work without declaring it; never written on-chain, nothing is signed
"""

from __future__ import annotations

from enum import IntEnum


class Verdict(IntEnum):
    NONE = 0
    ORIGINAL = 1
    DERIVATIVE = 2
    DUPLICATE = 3
