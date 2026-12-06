"""D08 descriptive assessment: no actuator permission or new charge intent."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from pb_domain import BatteryIdentity, ChargeIntent
from runtime.charge.strategy.desulfation import DesulfationResearchDomain
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
from runtime.charge.evidence.functional_comparison import ReviewedFunctionalComparison


class TerminationReason(str, Enum):
    PROFILE_COMPLETE = "PROFILE_COMPLETE"
    FUNCTION_SUFFICIENT = "FUNCTION_SUFFICIENT"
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


class ServiceStrategy(str, Enum):
    """Read-only next-service advice; never an actuator instruction."""
    USE = "USE"
    OBSERVE = "OBSERVE"
    ORDINARY_CHARGE = "ORDINARY_CHARGE"
    DIAGNOSTIC = "DIAGNOSTIC"
    RECOVERY_REVIEW = "RECOVERY_REVIEW"
    STOP = "STOP"


class AssessmentConfidence(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


@dataclass(frozen=True)
class ServiceObservation:
    """Observed inputs kept separate from interpretation and hypotheses."""
    voltage_v: float | None
    current_a: float | None
    temperature_c: float | None
    source: str
    reference: str
    fresh: bool
    external_test_reference: str = ""
    specific_gravity_reference: str = ""

    def __post_init__(self):
        import math
        for value in (self.voltage_v, self.current_a, self.temperature_c):
            if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
                raise ValueError("observations must be finite measured values")
        if type(self.fresh) is not bool or not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("observation provenance and freshness required")
        if not isinstance(self.reference, str) or not self.reference.strip():
            raise ValueError("observation reference required")


@dataclass(frozen=True)
class ServiceAssessment:
    """Initial battery service assessment; does not grant START or a profile."""
    strategy: ServiceStrategy
    facts: tuple[str, ...]
    hypotheses: tuple[str, ...]
    confidence: AssessmentConfidence
    reasons: tuple[str, ...]
    observation: ServiceObservation
    history_reference: str = ""
    charge_need_reference: str = ""
    function_reference: str = ""
    comparison_effect: str = "UNKNOWN"
    comparison_reason: str = ""
    comparison_gain_interval: tuple[float, float] | None = None
    post_service_next_action: str = ""
    post_service_reason: str = ""
    # Existing reviewed, source-backed treatment method. Advice only:
    # never confers physical START/HV authority or a model workpoint.
    recovery_method_reference: str = ""


def assess_initial_service(*, battery: BatteryIdentity, observation: ServiceObservation,
                           function: FunctionalAssessment,
                           function_reference: str = "", history_reference: str = "",
                           ordinary_charge_needed: bool | None = None,
                           diagnostic_question: str = "",
                           diagnostic_admitted: bool = False,
                           recovery_review: RecoveryReview = RecoveryReview.NOT_REQUESTED,
                           recovery_admitted: bool = False,
                           dangerous_defect: bool | None = None,
                           defect_reference: str = "",
                           reviewed_evidence_current: bool = False) -> ServiceAssessment:
    """Select a conservative service direction from explicit independent evidence.

    This is the pre-START decision seam. Values are recorded as observations;
    no U/I/T threshold, chemistry inference, START permission, or profile is
    created here. Unknown inputs resolve to observation/review.
    """
    if not isinstance(battery, BatteryIdentity) or not isinstance(observation, ServiceObservation):
        raise ValueError("typed battery identity and observation required")
    if not isinstance(function, FunctionalAssessment):
        raise ValueError("typed functional assessment required")
    if (function is not FunctionalAssessment.UNKNOWN
            and (not isinstance(function_reference, str) or not function_reference.strip())):
        raise ValueError("independent functional evidence reference required")
    if dangerous_defect is not None and type(dangerous_defect) is not bool:
        raise ValueError("dangerous defect must be explicitly true, false, or unknown")
    if dangerous_defect is True and (not isinstance(defect_reference, str) or not defect_reference.strip()):
        raise ValueError("independent dangerous-defect reference required")
    if not isinstance(diagnostic_question, str) or not isinstance(history_reference, str):
        raise ValueError("question and history references must be text")
    if ordinary_charge_needed is not None and type(ordinary_charge_needed) is not bool:
        raise ValueError("charge need must be explicitly true, false, or unknown")
    if type(diagnostic_admitted) is not bool or type(recovery_admitted) is not bool:
        raise ValueError("diagnostic and recovery admission must be explicit")
    if type(reviewed_evidence_current) is not bool:
        raise ValueError("current independent review must be explicit")
    if not isinstance(recovery_review, RecoveryReview):
        raise ValueError("typed recovery review required")
    facts = tuple(name for name, value in (
        ("voltage_observed", observation.voltage_v),
        ("current_observed", observation.current_a),
        ("temperature_observed", observation.temperature_c),
        ("external_test_recorded", observation.external_test_reference or None),
        ("specific_gravity_recorded", observation.specific_gravity_reference or None),
        ("function_assessed", function_reference if function is not FunctionalAssessment.UNKNOWN else None),
        ("history_available", history_reference or None),
    ) if value is not None)
    hypotheses = ()
    reasons: list[str] = []
    if dangerous_defect is True:
        strategy, confidence = ServiceStrategy.STOP, AssessmentConfidence.MEDIUM
        reasons.append("independently_assessed_dangerous_defect")
    elif not observation.fresh and not reviewed_evidence_current:
        # Legacy callers retain the original stale-evidence rule. A current,
        # exact-battery independently referenced review may advise a next
        # service choice without requiring a NEW D01 sensor reading.
        # This flag never becomes START or physical safety admission.
        strategy, confidence = ServiceStrategy.OBSERVE, AssessmentConfidence.LOW
        reasons.append("observation_not_fresh")
    elif function is FunctionalAssessment.ADEQUATE and ordinary_charge_needed is False:
        strategy, confidence = ServiceStrategy.USE, AssessmentConfidence.MEDIUM
        reasons.append("function_adequate_no_charge_need")
    elif ordinary_charge_needed is True:
        # D18/S04: a separately evidenced normal-charge need can precede
        # functional qualification. A C20 test is NOT a prerequisite for
        # ordinary charging; existing profile and physical Safety still admit.
        strategy, confidence = ServiceStrategy.ORDINARY_CHARGE, AssessmentConfidence.MEDIUM
        reasons.append("independent_charge_need")
    elif (recovery_review is RecoveryReview.CANDIDATE_REVIEWED
          and recovery_admitted is True and function is FunctionalAssessment.INSUFFICIENT):
        # Independently reviewed function and a separately admitted method
        # can be proposed even without a FRESH D01 Native snapshot. Actual
        # physical START still has its own current telemetry/Safety admission.
        strategy, confidence = ServiceStrategy.RECOVERY_REVIEW, AssessmentConfidence.MEDIUM
        reasons.append("reviewed_recovery_basis_and_existing_admission")
    elif function is FunctionalAssessment.UNKNOWN:
        if diagnostic_question.strip() and diagnostic_admitted:
            strategy, confidence = ServiceStrategy.DIAGNOSTIC, AssessmentConfidence.MEDIUM
            reasons.append("specific_question_and_existing_admission")
        else:
            strategy, confidence = ServiceStrategy.OBSERVE, AssessmentConfidence.LOW
            reasons.append("function_unknown_without_admitted_diagnostic")
    elif ordinary_charge_needed is None:
        strategy, confidence = ServiceStrategy.OBSERVE, AssessmentConfidence.LOW
        reasons.append("charge_need_unknown")
    elif diagnostic_question.strip() and diagnostic_admitted is True:
        strategy, confidence = ServiceStrategy.DIAGNOSTIC, AssessmentConfidence.MEDIUM
        reasons.append("specific_question_and_existing_admission")
    else:
        strategy, confidence = ServiceStrategy.OBSERVE, AssessmentConfidence.LOW
        reasons.append("no_supported_service_action")
    if not battery.manufacturer.strip() or not battery.model.strip():
        hypotheses += ("battery_model_unidentified",)
        if strategy in {ServiceStrategy.RECOVERY_REVIEW, ServiceStrategy.DIAGNOSTIC}:
            strategy, confidence = ServiceStrategy.OBSERVE, AssessmentConfidence.LOW
            reasons.append("identity_incomplete")
    return ServiceAssessment(strategy, facts, hypotheses, confidence, tuple(reasons),
                             observation, history_reference,
                             function_reference=function_reference)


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


class MixPurpose(str, Enum):
    MIXING = "MIXING"
    EQUALIZATION = "EQUALIZATION"
    FINISH = "FINISH"


@dataclass(frozen=True)
class MixObjective:
    """Reviewed purpose, not a generic license for all HV/MIX stages.

    Historical objective defaults to MIXING only; EQUALIZATION/FINISH can be
    stored as separately reviewed scientific purposes but require their own
    model-specific strategy and are NOT admitted by the MIXING owner.
    """
    profile: str
    evidence_reference: str
    free_electrolyte_confirmed: bool
    applicability_confirmed: bool
    safe_domain_established: bool
    purpose: MixPurpose = MixPurpose.MIXING

    def __post_init__(self):
        if not isinstance(self.purpose, MixPurpose):
            raise ValueError("explicit known MIX/FINISH purpose required")
        if (self.profile not in {"Ca/Ca", "EFB"}
                or not isinstance(self.evidence_reference, str)
                or not self.evidence_reference.strip()
                or any(type(value) is not bool for value in (
                    self.free_electrolyte_confirmed,
                    self.applicability_confirmed,
                    self.safe_domain_established))):
            raise ValueError("independent flooded MIX purpose invalid")

    def reviewed_for(self, profile: str) -> bool:
        return (self.profile == profile
                and self.free_electrolyte_confirmed is True
                and self.applicability_confirmed is True
                and self.safe_domain_established is True)

    def established_for(self, profile: str) -> bool:
        return (self.reviewed_for(profile)
                and self.purpose is MixPurpose.MIXING)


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
    ordinary_charge_needed: bool | None = None
    charge_need_reference: str = ""
    functional_comparison: ReviewedFunctionalComparison | None = None
    # Independently documented, explicitly reviewed P11 OFF diagnostic reason.
    # Absence means no P11 operation. Stored with the existing append-only
    # service review; not a current/voltage setting or an execution grant.
    p11_diagnostic_off_reference: str = ""
    # Model-specific flooded MIX purpose, independent from numeric voltage/
    # current recipe. Persisted in the existing append-only battery review.
    mix_objective: MixObjective | None = None
    # Reviewed, ordered P09/P11 research proposals, NOT an execution grant.
    # Empty for historical and ordinary service reviews.
    reviewed_desulf_alternatives: tuple = ()
    # Exact-model manufacturer FINISH document; not a new output program.
    manufacturer_finish_review: object | None = None

    def __post_init__(self):
        if not isinstance(self.function, FunctionalAssessment):
            raise ValueError("explicit functional assessment required")
        if self.history_kind not in {"ordinary_charge", "confirmed_loss", "unknown"}:
            raise ValueError("invalid history kind")
        if self.dangerous_defect is not None and type(self.dangerous_defect) is not bool:
            raise ValueError("invalid defect assessment")
        if self.ordinary_charge_needed is not None and type(self.ordinary_charge_needed) is not bool:
            raise ValueError("charge-need assessment must be true, false or unknown")
        if not isinstance(self.charge_need_reference, str):
            raise ValueError("charge-need evidence reference must be text")
        if self.ordinary_charge_needed is not None and not self.charge_need_reference.strip():
            raise ValueError("independent charge-need decision requires evidence reference")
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
        if self.functional_comparison is not None:
            from runtime.charge.evidence.functional_comparison import ReviewedFunctionalComparison
            if not isinstance(self.functional_comparison, ReviewedFunctionalComparison):
                raise ValueError("typed independent functional comparison required")
        if self.mix_objective is not None:
            if not isinstance(self.mix_objective, MixObjective):
                raise ValueError("MIX objective must be typed independent evidence")
            if not self.mix_objective.reviewed_for(self.mix_objective.profile):
                raise ValueError("MIX objective incomplete or not flooded")
        if (not isinstance(self.p11_diagnostic_off_reference, str)
                or (self.p11_diagnostic_off_reference.strip()
                    and (self.reviewed_budget is None
                         or self.desulfation_domain is None
                         or not self.method_reference.strip()))):
            raise ValueError("P11 diagnostic OFF requires reviewed method, domain and budget")
        from runtime.charge.evidence.reviewed_desulf_alternatives import (
            validate_reviewed_desulf_alternatives,
        )
        validate_reviewed_desulf_alternatives(
            self.reviewed_desulf_alternatives,
            method_reference=self.method_reference,
            domain=self.desulfation_domain,plan=self.reviewed_budget,
            p11_reference=self.p11_diagnostic_off_reference,
        )
        if self.manufacturer_finish_review is not None:
            from runtime.charge.evidence.manufacturer_finish_review import ManufacturerFinishReview
            if not isinstance(self.manufacturer_finish_review,ManufacturerFinishReview):
                raise ValueError("exact_model_finish_review_typed_required")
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


def _research_local_method_binding(document,review):
    """The existing D18 immutable stage inventory can own a local review.

    The external v2 START identity always remains unchanged (NORMAL here).
    No independent review can be synthesized by changing v2_intent/scope.
    """
    from collections.abc import Mapping
    snap=document.get("research_composite_session_v1")
    if (not isinstance(snap,Mapping)
            or not isinstance(snap.get("method_reviews_v1"),list)
            or snap.get("session_id")!=review.session_id
            or snap.get("battery_id")!=review.battery_id):
        return False
    current=snap.get("current_stage")
    program=snap.get("program_snapshot")
    stage=next((x for x in program.get("stages",())
                if x.get("id")==current),None) if isinstance(program,Mapping) else None
    if not isinstance(stage,Mapping):
        return False
    is_desulf=stage.get("operation")=="desulf"
    is_r01=(stage.get("operation")=="step"
            and stage.get("recovery_method")=="R01")
    is_step_recovery=is_desulf or is_r01
    is_mix=False
    source_id=current
    if stage.get("operation") in ("mix","native"):
        from application.research_mix_existing_owner import reviewed_mix_pair
        try:
            pair=reviewed_mix_pair(program)
        except (ValueError,TypeError,KeyError):
            pair=None
        if pair is not None and current in (
                pair[0]["id"],pair[1]["id"]):
            is_mix=True
            source_id=pair[0]["id"]
    pinned=next((x for x in snap["method_reviews_v1"]
                 if isinstance(x,Mapping) and x.get("stage_id")==source_id),None)
    return (pinned is not None
            and (is_step_recovery or is_mix)
            and pinned.get("intent")==review.intent
            and pinned.get("scope")==review.scope
            and pinned.get("review_id")==review.review_id
            and pinned.get("battery_id")==review.battery_id
            and ((is_step_recovery and review.scope.startswith("step:"))
                 or (is_mix and review.scope=="default"))
            and snap.get("session_id")==review.session_id
            and document.get("v2_intent") in (review.intent,"normal"))


def _research_method_review_retired(previous,current):
    """Positive original D18 budget+actual physical terminal OFF stage switch."""
    prior=previous.get("research_composite_session_v1")
    after=current.get("research_composite_session_v1")
    if (not isinstance(prior,dict) or not isinstance(after,dict)
            or prior.get("method_reviews_v1")!=after.get("method_reviews_v1")
            or prior.get("current_stage")==after.get("current_stage")
            or not isinstance(prior.get("stage_results"),list)
            or not isinstance(after.get("stage_results"),list)
            or len(after["stage_results"])!=len(prior["stage_results"])+1
            or after["stage_results"][:-1]!=prior["stage_results"]):
        return False
    event=after["stage_results"][-1]
    observed=event.get("observed") if isinstance(event,dict) else None
    result=observed.get("model_desulf") if isinstance(observed,dict) else None
    r01=observed.get("model_r01") if isinstance(observed,dict) else None
    if result is None and r01 is not None:
        source=prior.get("program_snapshot",{})
        stage=next((x for x in source.get("stages",())
                    if x.get("id")==prior.get("current_stage")),None)
        if (not isinstance(stage,dict)
                or stage.get("operation")!="step"
                or stage.get("recovery_method")!="R01"):
            return False
        result=r01
    mix=observed.get("model_mix") if isinstance(observed,dict) else None
    old=previous.get("service_review_v1")
    if not isinstance(old,dict):
        return False
    review=SessionServiceReview(**old)
    if (event.get("stage")==prior["current_stage"]
            and event.get("outcome")=="COMPLETED"
            and isinstance(mix,dict)
            and mix.get("mix_stage_id")==event.get("stage")
            and mix.get("session_id")==review.session_id
            and mix.get("battery_id")==review.battery_id
            and isinstance(mix.get("independent_mix_off_witness"),str)
            and mix["independent_mix_off_witness"].startswith(
                "execution-port-off:")
            and after.get("completed_mix_physical_off")==mix
            and isinstance(after.get("method_reviews_v1"),list)
            and any(x.get("stage_id")==mix.get("native_stage_id")
                    and x.get("review_id")==review.review_id
                    and x.get("intent")==review.intent
                    for x in after["method_reviews_v1"] if isinstance(x,dict))):
        return True
    return (event.get("stage")==prior["current_stage"]
            and event.get("outcome") in ("COMPLETED","GOAL_REACHED")
            and isinstance(event.get("verified_off_reference"),str)
            and event["verified_off_reference"].startswith("execution-port-off:")
            and isinstance(result,dict)
            and result.get("review_id")==review.review_id
            and result.get("stage_id")==event.get("stage")
            and result.get("physical_off_witness")==event["verified_off_reference"]
            and isinstance(result.get("budget_retirement_reference"),str)
            and bool(result["budget_retirement_reference"])
            and isinstance(result.get("completed_phases"),list)
            and bool(result["completed_phases"])
            and result.get("chemical_effect_qualified") is False
            and after.get("current_stage")!=prior.get("current_stage"))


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
            or (review.intent != document.get("v2_intent")
                and not _research_local_method_binding(document,review))):
        raise ValueError("service review identity mismatch")
    native = document.get("native_recipe_selection_v1")
    if review.scope.startswith("native:"):
        if not isinstance(native,dict) or review.scope != f"native:{native.get('name')}:{native.get('version')}":
            raise ValueError("service review native scope mismatch")
    elif native is not None:
        # A D34 composite begins with default-scope recovery review but may
        # subsequently bind its immutable Native stage. Only its exact
        # current-stage pinned RECOVERY/MIX pair may share that review;
        # ordinary standalone Native still requires native:name:version.
        from application.research_mix_existing_owner import (
            research_native_scope_in_document,
        )
        if not research_native_scope_in_document(document,review,native):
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
            if not _research_method_review_retired(previous,document):
                raise ValueError("existing service review binding lost")
        document.pop(SERVICE_REVIEW_KEY,None)
        return
    if not isinstance(current,SessionServiceReview):
        raise ValueError("invalid service review object")
    document[SERVICE_REVIEW_KEY]=current.document()
    read_session_service_review(document)
    if same_session:
        if (SERVICE_REVIEW_KEY in previous
                and previous[SERVICE_REVIEW_KEY]!=document[SERVICE_REVIEW_KEY]):
            raise ValueError("service review binding changed in active session")
        if SERVICE_REVIEW_KEY not in previous:
            if (not _research_local_method_binding(document,current)
                    or previous.get("research_composite_session_v1",{}).get(
                        "method_reviews_v1")!=document[
                            "research_composite_session_v1"]["method_reviews_v1"]):
                raise ValueError("unapproved service review activated within session")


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
