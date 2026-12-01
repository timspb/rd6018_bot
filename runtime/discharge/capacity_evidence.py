"""Turn one independently finalised CAPACITY attempt into functional evidence.

Consumes the existing D18 reducer/finaliser without inventing Q, SOH, CCA,
C20 equivalence, SOC or battery condition from charger input Ah or BW counters.
A complete metrological witness is external; no actual BW600-FX producer exists
until physical acceptance. Never issues output commands.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite

from runtime.discharge.offline_monitor import DischargeTick, finalize_observed_discharge
from runtime.discharge.program import DischargeProgram, DischargeRegulation
from runtime.discharge.stop_policy import Reason, Result
from runtime.charge.evidence.functional_comparison import (
    FunctionalMeasurement, FunctionalMetric,
)


class CapacityEvidenceStatus(str, Enum):
    QUALIFIED = "QUALIFIED"
    NOT_CAPACITY = "NOT_CAPACITY"
    INCOMPLETE = "INCOMPLETE"
    EVIDENCE_INVALID = "EVIDENCE_INVALID"


@dataclass(frozen=True)
class IndependentCapacityReview:
    battery_id: str
    session_id: str
    program_reference: str
    method_reference: str
    preparation_protocol_reference: str
    observation_reference: str
    completed_at_s: float
    battery_temperature_c: float
    uncertainty_ah: float
    # Distinct witnessed facts; a BW RUN flag or OFF command ACK cannot
    # produce any of these flags by itself.
    current_and_voltage_metrology_reviewed: bool
    exact_discharge_method_reviewed: bool
    independent_physical_load_off: bool
    exposure_until_physical_off_bounded: bool
    full_protocol_coverage_verified: bool
    # D12 scientific preparation qualification: observed Ah removed from an
    # unknown SOC is NOT a capacity baseline. References are independent of
    # the discharge endpoint, and the same reviewed METHOD must be used for
    # both matched capacity tests. No numeric charging profile is invented.
    full_charge_preparation_reviewed: bool = False
    post_charge_rest_reviewed: bool = False
    preparation_completed_at_s: float | None = None
    charge_preparation_reference: str | None = None
    preparation_rest_reference: str | None = None

    def valid(self) -> bool:
        strings = (
            self.battery_id, self.session_id, self.program_reference,
            self.method_reference, self.preparation_protocol_reference,
            self.observation_reference,
        )
        numbers=(self.completed_at_s,self.battery_temperature_c,self.uncertainty_ah)
        flags=(
            self.current_and_voltage_metrology_reviewed,
            self.exact_discharge_method_reviewed,
            self.independent_physical_load_off,
            self.exposure_until_physical_off_bounded,
            self.full_protocol_coverage_verified,
            self.full_charge_preparation_reviewed,
            self.post_charge_rest_reviewed,
        )
        return (all(isinstance(s,str) and s.strip() and s==s.strip() for s in strings)
                and all(type(n) in (float,int) and isfinite(n) for n in numbers)
                and self.completed_at_s>0
                and self.uncertainty_ah>=0
                and all(type(x) is bool for x in flags))


@dataclass(frozen=True)
class CapacityEvidenceDecision:
    status: CapacityEvidenceStatus
    reason: str
    measurement: FunctionalMeasurement | None = None

    def metadata(self) -> dict:
        return {
            "status":self.status.value,
            "reason":self.reason,
            "functional_metric":(self.measurement.metric.value
                                  if self.measurement else None),
            "observed_ah":(self.measurement.value if self.measurement else None),
            "measurement_reference":(self.measurement.evidence_reference
                                     if self.measurement else None),
            "protocol_claim":"MATCHED_METHOD_AVAILABLE_CAPACITY_NOT_INFERRED_C20",
            "usable_function_qualified":False,
            "physical_output_authority":False,
        }


def reviewed_discharge_capacity(
    tick: DischargeTick, review: IndependentCapacityReview | None,
) -> CapacityEvidenceDecision:
    """Independent reviewed full-protocol Q may feed existing before/after.

    This is not a predicate that enables subsequent charge/discharge; it
    produces a *measurement*, not a conclusion or a physical OFF receipt.
    """
    def reject(status: CapacityEvidenceStatus, reason: str):
        return CapacityEvidenceDecision(status,reason)
    if not isinstance(tick,DischargeTick) or not isinstance(
            review,IndependentCapacityReview) or not review.valid():
        return reject(CapacityEvidenceStatus.EVIDENCE_INVALID,
                      "capacity_typed_independent_review_missing")
    attempt=tick.attempt
    profile=attempt.program
    if profile.mode is not DischargeProgram.CAPACITY or (
            profile.regulation is not DischargeRegulation.CC):
        return reject(CapacityEvidenceStatus.NOT_CAPACITY,
                      "residual_unknown_soc_partial_load_or_non_cc_is_not_prepared_capacity")
    if (attempt.session_id != review.session_id
            or profile.battery_id != review.battery_id
            or profile.program_reference != review.program_reference
            or profile.method_reference != review.method_reference):
        return reject(CapacityEvidenceStatus.EVIDENCE_INVALID,
                      "capacity_review_exact_session_or_method_mismatch")
    # When a session has the real pre-ON reviewed charge/REST binding, the
    # final Qout measurement must preserve that same pairing and chronology.
    # Older independent manual measurement imports remain separate; this
    # does not infer a physical session for a missing legacy record.
    if attempt.prepared_start_at_s is not None:
        if (attempt.preparation_charge_session_reference !=
                review.charge_preparation_reference
                or attempt.preparation_rest_observation_reference !=
                review.preparation_rest_reference
                or review.preparation_completed_at_s is None
                or not review.preparation_completed_at_s <
                    attempt.prepared_start_at_s < review.completed_at_s):
            return reject(CapacityEvidenceStatus.INCOMPLETE,
                          "capacity_discharge_prestart_witness_disagrees_with_review")
    if (review.full_charge_preparation_reviewed is not True
            or review.post_charge_rest_reviewed is not True
            or type(review.preparation_completed_at_s) not in (int,float)
            or not isfinite(review.preparation_completed_at_s)
            or not 0 < review.preparation_completed_at_s < review.completed_at_s
            or any(not isinstance(ref,str) or not ref.strip()
                   for ref in (review.charge_preparation_reference,
                               review.preparation_rest_reference))
            or len({review.charge_preparation_reference,
                    review.preparation_rest_reference,
                    review.observation_reference}) != 3):
        return reject(CapacityEvidenceStatus.INCOMPLETE,
                      "capacity_requires_independent_full_charge_and_rest_before_discharge")
    if (review.current_and_voltage_metrology_reviewed is not True
            or review.exact_discharge_method_reviewed is not True
            or review.full_protocol_coverage_verified is not True
            or review.independent_physical_load_off is not True
            or review.exposure_until_physical_off_bounded is not True):
        return reject(CapacityEvidenceStatus.INCOMPLETE,
                      "capacity_independent_physical_or_metrology_proof_missing")
    if (attempt.stop is None
            or attempt.stop != tick.decision
            or tick.decision.reason is not Reason.ENDPOINT
            or tick.decision.result is not Result.CANDIDATE
            or attempt.qualified_coverage is not True
            or attempt.sample_count<2
            or attempt.last_sample is None
            or not isfinite(attempt.observed_ah)
            or not isfinite(attempt.observed_wh)
            or attempt.observed_ah<=0
            or attempt.observed_wh<=0
            or tick.exposure.observed_ah!=attempt.observed_ah
            or tick.exposure.observed_wh!=attempt.observed_wh):
        return reject(CapacityEvidenceStatus.INCOMPLETE,
                      "capacity_endpoint_or_integration_incomplete")
    if finalize_observed_discharge(
            tick,
            independent_physical_load_off=review.independent_physical_load_off,
            total_exposure_until_physical_off_bounded=(
                review.exposure_until_physical_off_bounded),
            full_protocol_coverage_verified=(
                review.full_protocol_coverage_verified)) is not Result.FULL:
        return reject(CapacityEvidenceStatus.INCOMPLETE,
                      "capacity_canonical_finalizer_not_full")
    if review.uncertainty_ah > attempt.observed_ah:
        return reject(CapacityEvidenceStatus.EVIDENCE_INVALID,
                      "capacity_uncertainty_exceeds_observed_charge")
    result=FunctionalMeasurement(
        battery_id=review.battery_id,
        metric=FunctionalMetric.AVAILABLE_CAPACITY_AH,
        value=attempt.observed_ah,
        uncertainty=review.uncertainty_ah,
        measured_at_s=review.completed_at_s,
        evidence_reference=review.observation_reference,
        method_reference=review.method_reference,
        preparation_protocol_reference=review.preparation_protocol_reference,
        temperature_c=review.battery_temperature_c,
        protocol_qualified=True,
        capacity_preparation_reviewed=True,
        charge_preparation_reference=review.charge_preparation_reference,
        rest_preparation_reference=review.preparation_rest_reference,
        preparation_completed_at_s=review.preparation_completed_at_s,
    )
    return CapacityEvidenceDecision(
        CapacityEvidenceStatus.QUALIFIED,
        "reviewed_full_cc_discharge_to_method_cutoff_with_physical_off",
        result,
    )


__all__ = [
    "IndependentCapacityReview","CapacityEvidenceStatus",
    "CapacityEvidenceDecision","reviewed_discharge_capacity",
]
