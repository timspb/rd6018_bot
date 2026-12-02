"""Read-only, model-specific readiness review before capacity preparation.

A NORMAL MAIN completion and Native R18 OFF prove only an electrical endpoint.
Neither a stored battery review nor D063 passive voltage measurements are a
full-charge certificate. This module never constructs the independent positive
ReviewedFullChargePreparation required by D18, and never controls hardware.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any, Mapping

from pb_domain import BatteryIdentity, ChargeIntent
from battery_registry import StoredServiceReview
from runtime.charge.evidence.manufacturer_finish_review import (
    FinishRequirement, ManufacturerFinishReview,
)
from runtime.charge.programs.native_recipe_session import (
    SESSION_KEY, NativeRecipeSessionSelection,
)
from application.recipe_policy import chemistry_for_profile


@dataclass(frozen=True)
class ChargePreparationStatus:
    battery_id: str
    status: str
    reason: str
    terminal_off_historically_witnessed: bool = False
    model_method_reference: str | None = None
    manufacturer_finish_requirement: str | None = None
    full_model_charge_qualified: bool = False
    postcharge_rest_qualified: bool = False
    capacity_discharge_authorized: bool = False

    def __post_init__(self):
        if (not isinstance(self.battery_id, str) or not self.battery_id.strip()
                or not isinstance(self.status, str) or not self.status
                or not isinstance(self.reason, str) or not self.reason
                or type(self.terminal_off_historically_witnessed) is not bool
                or self.full_model_charge_qualified is not False
                or self.postcharge_rest_qualified is not False
                or self.capacity_discharge_authorized is not False):
            raise ValueError("charge_preparation_status_cannot_grant_capacity_or_charge")


def assess_charge_preparation(
    battery: BatteryIdentity, session: Mapping[str, Any] | None,
    current_review: StoredServiceReview | None,
) -> ChargePreparationStatus:
    """Classify *historic* preparation evidence, never present Output state."""
    if not isinstance(battery, BatteryIdentity):
        raise ValueError("selected_registered_battery_required")

    def result(status: str, reason: str, *,
               off: bool = False, method: str | None = None,
               finish: str | None = None) -> ChargePreparationStatus:
        return ChargePreparationStatus(
            battery_id=battery.battery_id, status=status, reason=reason,
            terminal_off_historically_witnessed=off,
            model_method_reference=method,
            manufacturer_finish_requirement=finish,
        )

    if not isinstance(session, Mapping):
        return result("NO_SESSION", "no_current_canonical_charge_session")
    if session.get("v2_battery_id") != battery.battery_id:
        # A previous battery's terminal marker must never be shown as an
        # attribute or state of the selected battery.
        return result("NO_MATCHED_SESSION", "canonical_session_belongs_to_another_battery")
    sid = session.get("v2_trace_session_id")
    if (not isinstance(sid, str) or not sid.strip()
            or session.get("v2_intent") != ChargeIntent.NORMAL.value
            or session.get("v2_authoritative") is not True
            or session.get("stage") != "Done"
            or session.get("terminal_session_id") != sid
            or session.get("completion_kind") != "terminal"
            or session.get("output_intent") != "off"):
        return result("MAIN_NOT_REVIEWABLY_FINISHED",
                      "matching_normal_terminal_session_not_present")
    try:
        if chemistry_for_profile(session.get("profile")) is not battery.chemistry:
            return result("PROFILE_BATTERY_MISMATCH",
                          "session_profile_does_not_match_registered_chemistry")
    except (ValueError, KeyError, TypeError):
        return result("PROFILE_BATTERY_MISMATCH",
                      "canonical_session_battery_profile_unrecognized")
    receipt = session.get("normal_terminal_off_observed_v1")
    if not isinstance(receipt, Mapping):
        return result("OFF_WITNESS_MISSING", "terminal_off_is_only_an_intent")
    saved, off, started = (
        session.get("saved_at"), receipt.get("observed_at_s"),
        session.get("v2_trace_started_at"),
    )
    if (type(receipt.get("version")) is not int
            or receipt.get("version") != 1
            or receipt.get("source") != "execution_port_native_r18_off"
            or receipt.get("session_id") != sid
            or receipt.get("battery_id") != battery.battery_id
            or not isinstance(receipt.get("off_witness"), str)
            or not receipt["off_witness"].startswith("execution-port-off:")
            or any(receipt.get(key) is not False for key in (
                "model_full_charge_qualified",
                "postcharge_rest_qualified", "authorizes_next_stage"))
            or any(type(x) not in (int, float) or not isfinite(x)
                   for x in (saved, off, started))
            or not 0 < started <= saved <= off <= saved + 600):
        return result("OFF_WITNESS_INVALID", "terminal_native_off_provenance_disagrees")

    if (not isinstance(current_review, StoredServiceReview)
            or current_review.current is not True
            or current_review.identity != battery
            or current_review.intent is not ChargeIntent.NORMAL
            or not 0 < current_review.reviewed_at <= started):
        return result("MODEL_REVIEW_MISSING",
                      "no_current_pre_session_exact_battery_normal_review", off=True)

    selected = session.get(SESSION_KEY)
    scope = "default"
    if selected is not None:
        try:
            bound = NativeRecipeSessionSelection.from_document(dict(selected))
            if (bound.intent != ChargeIntent.NORMAL.value
                    or bound.profile != session["profile"]):
                raise ValueError("foreign_session_recipe")
        except (ValueError, TypeError, KeyError, AttributeError):
            return result("RECIPE_BINDING_INVALID",
                          "session_native_recipe_identity_not_qualified", off=True)
        scope = f"native:{bound.name}:{bound.version}"
    if current_review.recipe_scope != scope:
        return result("RECIPE_REVIEW_MISMATCH",
                      "current_method_review_not_pinned_to_charging_session", off=True)

    method = current_review.evidence.manufacturer_finish_review
    if not isinstance(method, ManufacturerFinishReview) or not method.for_battery(battery):
        return result("MODEL_METHOD_UNESTABLISHED",
                      "exact_manufacturer_charge_finish_method_not_reviewed", off=True)
    ref = method.evidence_reference
    if method.requirement is FinishRequirement.SEPARATE_FINISH_REQUIRED:
        return result("SEPARATE_FINISH_NOT_OBSERVED",
                      "normal_main_off_does_not_execute_required_model_finish",
                      off=True, method=ref, finish=method.requirement.value)
    if method.requirement is FinishRequirement.MAIN_ONLY:
        return result("MODEL_MAIN_ONLY_REQUIRES_INDEPENDENT_ACCEPTANCE",
                      "reviewed_main_only_endpoint_needs_separate_full_charge_and_rest_acceptance",
                      off=True, method=ref, finish=method.requirement.value)
    return result("MODEL_METHOD_UNESTABLISHED",
                  "manufacturer_finish_requirement_unrecognized", off=True)


__all__ = ["ChargePreparationStatus", "assess_charge_preparation"]
