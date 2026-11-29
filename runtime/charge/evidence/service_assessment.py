"""D08 descriptive assessment: no actuator permission or new charge intent."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from pb_domain import BatteryIdentity, ChargeIntent


class TerminationReason(str, Enum):
    PROFILE_COMPLETE = "PROFILE_COMPLETE"
    LIMIT_STOP = "LIMIT_STOP"
    DATA_INVALID = "DATA_INVALID"
    SAFETY_STOP = "SAFETY_STOP"
    TARGET_UNESTABLISHED = "TARGET_UNESTABLISHED"


class FunctionalAssessment(str, Enum):
    UNKNOWN = "UNKNOWN"
    ADEQUATE = "ADEQUATE"
    INSUFFICIENT = "INSUFFICIENT"


class RecoveryReview(str, Enum):
    NOT_REQUESTED = "NOT_REQUESTED"
    NO_NEED = "NO_NEED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    SAFETY_STOP = "SAFETY_STOP"
    CANDIDATE_REVIEWED = "CANDIDATE_REVIEWED"


@dataclass(frozen=True)
class ServiceOutcome:
    termination: TerminationReason
    function: FunctionalAssessment = FunctionalAssessment.UNKNOWN
    evidence_reference: str | None = None

    def __post_init__(self):
        if not isinstance(self.termination, TerminationReason) or not isinstance(self.function, FunctionalAssessment):
            raise ValueError("explicit outcome categories required")
        if self.function != FunctionalAssessment.UNKNOWN and not (
            isinstance(self.evidence_reference, str) and self.evidence_reference.strip()
        ):
            raise ValueError("functional conclusion requires separate evidence")


def describe_outcome(outcome: ServiceOutcome) -> str:
    return ("D08_OUTCOME | termination=" + outcome.termination.value
            + " | function=" + outcome.function.value
            + " | physical_off=not_asserted")


def review_recovery(
    *, battery: BatteryIdentity, intent: ChargeIntent,
    function: FunctionalAssessment, ordinary_charge_adequate: bool | None,
    safe_domain_established: bool | None, dangerous_defect: bool | None,
    recovery_basis: str | None,
    confirmed_loss_history: bool | None = None,
) -> RecoveryReview:
    """Classify review needs, never admit START or approve a numeric profile.

    A basis can be independent D08 research, not necessarily a manufacturer
    recovery recommendation. Existing safety and execution owners remain required.
    """
    if dangerous_defect is True or safe_domain_established is False:
        return RecoveryReview.SAFETY_STOP
    if intent not in (ChargeIntent.RECOVERY, ChargeIntent.CONDITIONING):
        return RecoveryReview.NOT_REQUESTED
    if function == FunctionalAssessment.ADEQUATE:
        return RecoveryReview.NO_NEED
    if (not isinstance(battery, BatteryIdentity) or not battery.model.strip()
            or not battery.manufacturer.strip()
            or function != FunctionalAssessment.INSUFFICIENT
            or (ordinary_charge_adequate is not True and confirmed_loss_history is not True)
            or safe_domain_established is not True or dangerous_defect is not False
            or not isinstance(recovery_basis, str) or not recovery_basis.strip()):
        return RecoveryReview.REVIEW_REQUIRED
    return RecoveryReview.CANDIDATE_REVIEWED


@dataclass(frozen=True)
class MixObjective:
    """Reviewed, independent free-electrolyte objective; no new setpoints."""
    profile: str
    evidence_reference: str
    free_electrolyte_confirmed: bool
    applicability_confirmed: bool
    safe_domain_established: bool

    def established_for(self, profile: str) -> bool:
        return (
            profile in {"Ca/Ca", "EFB"}
            and self.profile == profile
            and isinstance(self.evidence_reference, str)
            and bool(self.evidence_reference.strip())
            and self.free_electrolyte_confirmed is True
            and self.applicability_confirmed is True
            and self.safe_domain_established is True
        )
