"""D08 descriptive assessment: no actuator permission or new charge intent."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from pb_domain import BatteryIdentity, ChargeIntent
from runtime.charge.strategy.desulfation import DesulfationResearchDomain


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


@dataclass(frozen=True)
class ServiceReviewEvidence:
    """Documented human assessment, not inferred from condition or charge Ah.

    References point to actual observations and the reviewed method/domain.
    They are retained verbatim; this object does not verify their science.
    """
    function: FunctionalAssessment
    history_kind: str
    dangerous_defect: bool | None
    function_reference: str = ""
    history_reference: str = ""
    method_reference: str = ""
    domain_reference: str = ""
    defect_reference: str = ""
    desulfation_domain: DesulfationResearchDomain | None = None

    def __post_init__(self):
        if not isinstance(self.function, FunctionalAssessment):
            raise ValueError("explicit functional assessment required")
        if self.history_kind not in {"ordinary_charge", "confirmed_loss", "unknown"}:
            raise ValueError("invalid history kind")
        if self.dangerous_defect is not None and type(self.dangerous_defect) is not bool:
            raise ValueError("invalid defect assessment")
        for value in (self.function_reference, self.history_reference,
                      self.method_reference, self.domain_reference, self.defect_reference):
            if not isinstance(value, str):
                raise ValueError("evidence references must be text")
        if self.desulfation_domain is not None:
            if not isinstance(self.desulfation_domain, DesulfationResearchDomain):
                raise ValueError("typed DESULF research domain required")
            if (not self.domain_reference.strip()
                    or self.desulfation_domain.evidence_reference != self.domain_reference):
                raise ValueError("numeric DESULF domain must refer to reviewed domain evidence")
        if self.function is not FunctionalAssessment.UNKNOWN and not self.function_reference.strip():
            raise ValueError("functional assessment requires evidence")
        if self.history_kind != "unknown" and not self.history_reference.strip():
            raise ValueError("charge/loss history requires evidence")
        if self.dangerous_defect is not None and not self.defect_reference.strip():
            raise ValueError("defect assessment requires evidence")

    def assess(self, battery: BatteryIdentity, intent: ChargeIntent) -> RecoveryReview:
        return review_recovery(
            battery=battery, intent=intent, function=self.function,
            ordinary_charge_adequate=self.history_kind == "ordinary_charge",
            confirmed_loss_history=self.history_kind == "confirmed_loss",
            dangerous_defect=self.dangerous_defect,
            safe_domain_established=True if self.domain_reference.strip() else None,
            recovery_basis=self.method_reference,
        )
