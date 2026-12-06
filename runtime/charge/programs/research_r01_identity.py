"""Explicit R01 identity in an independently reviewed original method.

A generic Step current tail is not sufficient to classify a recovery method
as additional-CV R01; an original reviewed source must identify that method.
"""
from __future__ import annotations

import re

_R01=re.compile(r"(?<![A-Z0-9])R01(?![A-Z0-9])")


def is_reviewed_r01(evidence) -> bool:
    return any(
        isinstance(value,str) and _R01.search(value.upper()) is not None
        for value in (getattr(evidence,"method_reference",None),
                      getattr(evidence,"domain_reference",None))
    )


__all__=["is_reviewed_r01"]
