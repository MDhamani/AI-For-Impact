"""Synthetic planted-defect benchmark generator (ADR 0009).

Owned by the co-dev on `benchmark-gen`. The rules author doesn't open this package
or its output until rules are tagged `rules-v0.1`.
"""

from courtside.benchgen.generate import Benchmark, generate

__all__ = ["Benchmark", "generate"]
