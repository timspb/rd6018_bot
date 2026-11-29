"""Independent paired-function projection from the already-loaded service review.

No registry polling, separate battery ownership, START authority, phase control
or implicit reclassification of an operator's current functional/charge-need
review. Only existing append-only service review records may carry the pair.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from runtime.charge.evidence.functional_comparison import (
    FunctionalComparisonAssessment, assess_functional_comparison,
)


@dataclass(frozen=True)
class FunctionalReviewProjection:
    assessment: FunctionalComparisonAssessment
    reference: str


def project_review_functional_comparison(*, review: Any, battery: Any
                                         ) -> FunctionalReviewProjection | None:
    if (review is None or getattr(review, "current", False) is not True
            or getattr(review, "identity", None) != battery):
        return None
    evidence = getattr(review, "evidence", None)
    pair = getattr(evidence, "functional_comparison", None)
    if pair is None:
        return None
    assessment = assess_functional_comparison(pair)
    return FunctionalReviewProjection(assessment, pair.review_reference)
