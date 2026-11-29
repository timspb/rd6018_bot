"""D08 descriptive assessment: no actuator permission or new charge intent."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from pb_domain import BatteryIdentity, ChargeIntent
from runtime.charge.strategy.desulfation import DesulfationResearchDomain
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan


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
    reviewed_budget: ReviewedBudgetPlan | None = None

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
        if self.reviewed_budget is not None:
            if not isinstance(self.reviewed_budget,ReviewedBudgetPlan) or self.desulfation_domain is None:
                raise ValueError("complete budget requires reviewed numeric DESULF domain")
            if any(p.limits.domain!=self.desulfation_domain
                   for p in self.reviewed_budget.phases
                   if p.phase_id in self.reviewed_budget.desulfation_phase_ids):
                raise ValueError("DESULF phase differs from reviewed domain")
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


SERVICE_REVIEW_KEY = "service_review_v1"


@dataclass(frozen=True)
class SessionServiceReview:
    review_id: int
    session_id: str
    battery_id: str
    intent: str
    scope: str

    def document(self) -> dict:
        from dataclasses import asdict
        return asdict(self)


def bind_service_review(host, *, review_id: int, scope: str) -> SessionServiceReview:
    return SessionServiceReview(review_id, host._v2_trace_session_id,
                                host._v2_battery_id, host._v2_intent.value, scope)


def read_session_service_review(document) -> SessionServiceReview | None:
    """Validate provenance without granting continuation or physical authority."""
    if SERVICE_REVIEW_KEY not in document:
        return None
    raw = document[SERVICE_REVIEW_KEY]
    if not isinstance(raw, dict) or set(raw) != {"review_id","session_id","battery_id","intent","scope"}:
        raise ValueError("invalid service review binding")
    review = SessionServiceReview(**raw)
    if (type(review.review_id) is not int or review.review_id <= 0
            or any(not isinstance(x,str) or not x.strip()
                   for x in (review.session_id,review.battery_id,review.scope))
            or review.intent not in ("recovery","conditioning")
            or review.session_id != document.get("v2_trace_session_id")
            or review.battery_id != document.get("v2_battery_id")
            or review.intent != document.get("v2_intent")):
        raise ValueError("service review identity mismatch")
    native = document.get("native_recipe_selection_v1")
    if review.scope.startswith("native:"):
        if not isinstance(native,dict) or review.scope != f"native:{native.get('name')}:{native.get('version')}":
            raise ValueError("service review native scope mismatch")
    elif native is not None:
        raise ValueError("service review scope mismatch")
    if review.scope != "default":
        parts = review.scope.split(":")
        if (len(parts)!=3 or parts[0] not in {"native","step"} or not parts[1]
                or not parts[2].isascii() or not parts[2].isdigit()
                or int(parts[2])<=0 or str(int(parts[2]))!=parts[2]):
            raise ValueError("invalid service review scope")
    return review


def project_service_review(host, document, previous) -> None:
    """Keep the accepted review in the same canonical session document."""
    current = getattr(host,"_service_review_binding",None)
    same_session = (document.get("v2_trace_session_id")
                    and document.get("v2_trace_session_id")==previous.get("v2_trace_session_id"))
    if current is None:
        if same_session and SERVICE_REVIEW_KEY in previous:
            raise ValueError("existing service review binding lost")
        document.pop(SERVICE_REVIEW_KEY,None)
        return
    if not isinstance(current,SessionServiceReview):
        raise ValueError("invalid service review object")
    document[SERVICE_REVIEW_KEY]=current.document()
    read_session_service_review(document)
    if same_session and SERVICE_REVIEW_KEY in previous and previous[SERVICE_REVIEW_KEY]!=document[SERVICE_REVIEW_KEY]:
        raise ValueError("service review binding changed in active session")


class UsefulEffect(str, Enum):
    UNKNOWN = "UNKNOWN"
    SUPPORTED = "SUPPORTED"
    INSUFFICIENT = "INSUFFICIENT"
    WORSENED = "WORSENED"


@dataclass(frozen=True)
class FunctionalResult:
    """Independent functional/effect assessment, never a derivative or Ah-in."""
    function: FunctionalAssessment = FunctionalAssessment.UNKNOWN
    effect: UsefulEffect = UsefulEffect.UNKNOWN
    function_reference: str = ""
    effect_reference: str = ""

    def __post_init__(self):
        if not isinstance(self.function,FunctionalAssessment) or not isinstance(self.effect,UsefulEffect):
            raise ValueError("typed functional result required")
        for value,ref,unknown in (
            (self.function,self.function_reference,FunctionalAssessment.UNKNOWN),
            (self.effect,self.effect_reference,UsefulEffect.UNKNOWN),
        ):
            if not isinstance(ref,str) or (value is not unknown and not ref.strip()):
                raise ValueError("independent assessment reference required")
