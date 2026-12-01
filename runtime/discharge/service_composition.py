"""Compose D18 scientific service plans from independent, optional modules.

Only the existing SequencePlan/SequenceCursor decide step order and track
reviews. This module owns no battery measurements, physical execution, timers,
database or automatic treatment selection.
"""
from __future__ import annotations

from dataclasses import dataclass

from runtime.discharge.program import DischargeProgram, ReviewedProgram
from runtime.discharge.sequence import SequencePlan, SequenceStep, SequenceStepKind


@dataclass(frozen=True)
class ServiceModules:
    battery_id: str
    review_reference: str
    diagnosis_reference: str
    # None means no initial capacity measurement: it is NOT silently inferred.
    baseline_capacity: ReviewedProgram | None = None
    treatment_reference: str | None = None
    post_capacity: ReviewedProgram | None = None
    # A standalone residual-charge diagnostic is not full capacity.
    residual_diagnostic: ReviewedProgram | None = None
    # An externally reviewed normal charge can be selected without a discharge.
    ordinary_charge_reference: str | None = None
    # A plan involving any discharge must explicitly finish with exactly one.
    final_charge_reference: str | None = None
    retirement_reference: str | None = None

    def __post_init__(self):
        if any(not isinstance(value, str) or not value.strip() for value in (
                self.battery_id, self.review_reference, self.diagnosis_reference)):
            raise ValueError("service_composition_identity_required")
        for value in (self.treatment_reference, self.ordinary_charge_reference,
                      self.final_charge_reference, self.retirement_reference):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError("service_composition_review_reference_invalid")
        loads = (self.baseline_capacity, self.post_capacity, self.residual_diagnostic)
        if any(p is not None and (not isinstance(p, ReviewedProgram)
                                 or p.battery_id != self.battery_id)
               for p in loads):
            raise ValueError("service_composition_load_battery_mismatch")
        if any(p is not None and p.mode is not DischargeProgram.CAPACITY
               for p in (self.baseline_capacity, self.post_capacity)):
            raise ValueError("service_composition_capacity_method_required")
        if self.residual_diagnostic is not None and (
                self.residual_diagnostic.mode is not DischargeProgram.RESIDUAL_CHARGE
                or self.baseline_capacity is not None or self.post_capacity is not None):
            raise ValueError("service_composition_residual_is_separate_diagnostic")
        if self.post_capacity is not None and self.treatment_reference is None:
            raise ValueError("post_treatment_capacity_requires_treatment_selection")
        # A proposed matched Qout comparison must be physically comparable at
        # construction time, not discover a different CC/cutoff at DB commit.
        if (self.baseline_capacity is not None
                and self.post_capacity is not None
                and self.baseline_capacity != self.post_capacity):
            raise ValueError("service_composition_matched_capacity_program_required")
        if self.residual_diagnostic is not None and self.treatment_reference is not None:
            raise ValueError("residual_diagnostic_not_a_treatment_baseline")
        if self.final_charge_reference and self.retirement_reference:
            raise ValueError("service_composition_final_disposition_ambiguous")
        if any(load is not None for load in loads) and not (
                self.final_charge_reference or self.retirement_reference):
            raise ValueError("service_composition_discharge_requires_final_decision")


def compose_service_plan(modules: ServiceModules) -> SequencePlan:
    """Return a review-only D18 plan; never schedule START or choose a treatment."""
    if not isinstance(modules, ServiceModules):
        raise ValueError("typed_service_modules_required")
    K = SequenceStepKind
    steps = [SequenceStep(K.INITIAL_DIAGNOSTICS, modules.diagnosis_reference)]

    def add(kind, ref, program=None):
        steps.append(SequenceStep(kind, ref, program))

    if modules.ordinary_charge_reference is not None:
        add(K.CHARGE_REVIEW, modules.ordinary_charge_reference)
    if modules.residual_diagnostic is not None:
        add(K.DISCHARGE, "residual-diagnostic", modules.residual_diagnostic)
    if modules.baseline_capacity is not None:
        add(K.CHARGE_REVIEW, "baseline-full-charge")
        add(K.REST_REVIEW, "baseline-postcharge-rest")
        add(K.DISCHARGE, "baseline-capacity", modules.baseline_capacity)
    if modules.treatment_reference is not None:
        add(K.TREATMENT_REVIEW, modules.treatment_reference)
        add(K.TREATMENT_COMPLETION, "independent-treatment-completion")
    if modules.post_capacity is not None:
        add(K.CHARGE_REVIEW, "post-treatment-full-charge")
        add(K.REST_REVIEW, "post-treatment-rest")
        add(K.DISCHARGE, "post-treatment-capacity", modules.post_capacity)
    if modules.final_charge_reference is not None:
        add(K.CHARGE_REVIEW, modules.final_charge_reference)
    elif modules.retirement_reference is not None:
        add(K.SERVICE_DISPOSITION, modules.retirement_reference)
    return SequencePlan(modules.battery_id, modules.review_reference,
                        tuple(steps), max_discharge_attempts=max(
                            1, sum(s.kind is K.DISCHARGE for s in steps)))


__all__ = ["ServiceModules", "compose_service_plan"]
