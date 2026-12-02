"""Reviewed exact-model FINISH in the existing durable step-recipe stage owner.

A FINISH phase is a bounded one-SET, one-OFF recipe. The normal owner already
owns physical START, conditional step transitions, fsynced runner, and OFF.
This adapter supplies the *additional* FINISH criteria, not another executor.

Production Native U/I/T and protection readbacks now feed the endpoint logic.
Physical admission remains separately required: without a verified earliest
energization epoch, containment and through-OFF bound FINISH stops. Virtual
tests may inject independent observations without granting runtime authority.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable
from application.finish_native_evidence import (
    NativeFinishWindow, qualify_native_finish_protections,
)

from runtime.charge.evidence.manufacturer_finish_review import (
    ManufacturerFinishReview, FinishRequirement,
)
from runtime.charge.strategy.manufacturer_finish_program import (
    FinishProgram, FinishObservation, FinishDisposition, decide_finish,
)
from runtime.charge.programs.recipe_schema import Recipe, parse_recipe
from runtime.charge.programs.recipe_engine import RecipeStepStop


@dataclass
class FinishExistingOwner:
    """One already-started typed FINISH recipe; no independent stage owner."""
    review: ManufacturerFinishReview
    session_id: str
    battery_id: str
    recipe_digest: str
    observation_from_owner: Callable[[], FinishObservation] | None = None
    endpoint_off_requested: bool = False
    endpoint_off_verified: bool = False
    endpoint_off_witness_reference: str | None = None
    # Second/final Native OFF after durable terminal step confirmation.
    terminal_off_witness_reference: str | None = None
    # Local Native callback consumption cursor; never restored as RUN authority.
    consumed_native: tuple[int, float] | None = None
    # Positive producer consumes actual Native cohorts and the original
    # durable step clock. Admission still requires a separately proved
    # physical containment/off-time contract from the SAME executor.
    physical_off_upper_s: float | None = None
    physical_guard_proven: bool = False
    physical_guard_source_reference: str | None = None
    # Earliest physically possible ON/SET epoch for this FINISH exposure.
    # Must be established by the original execution owner before its step
    # clock; otherwise the current process cannot derive a bounded dose.
    energization_lower_bound_s: float | None = None
    native_window: NativeFinishWindow = field(default_factory=NativeFinishWindow)

    def __post_init__(self):
        if (not isinstance(self.review, ManufacturerFinishReview)
                or self.review.requirement is not FinishRequirement.SEPARATE_FINISH_REQUIRED
                or not isinstance(self.review.program, FinishProgram)
                or any(not isinstance(x, str) or not x.strip()
                       for x in (self.session_id, self.battery_id, self.recipe_digest))):
            raise ValueError("reviewed_finish_exact_model_binding_required")

    def _prove_native_cohort(self, live, *, now_monotonic: float,
                             voltage_v: float, current_a: float):
        """Consume NEW exact Native data, rather than a trusted-fresh boolean."""
        from runtime.telemetry.native_observation import qualify_native_fields
        from collections.abc import Mapping
        if not isinstance(live, Mapping):
            raise RecipeStepStop("DATA_INVALID")
        channels={
            "battery_voltage":"battery_voltage",
            "current":"current",
            "temp_ext":"temp_ext",
            "regulation_code":"regulation_code",
            "output_state_code_v2":"output_state_code_v2",
            "set_voltage_readback_v2":"configured_voltage",
            "set_current_readback_v2":"configured_current",
        }
        raw,fresh=qualify_native_fields(
            live,fields=channels,now_monotonic=now_monotonic)
        if not fresh:
            raise RecipeStepStop("DATA_INVALID")
        vals={key:item["value"] for key,item in raw.items()}
        p=self.review.program
        if (vals["output_state_code_v2"]!=1
                or str(live.get("switch")).lower() not in {"on","true","1"}
                or vals["regulation_code"] not in (0,1)
                or vals["battery_voltage"] != float(voltage_v)
                or vals["current"] != float(current_a)
                or vals["set_voltage_readback_v2"] != p.voltage_setpoint_v
                or vals["set_current_readback_v2"] != p.current_setpoint_a):
            raise RecipeStepStop("DATA_INVALID")
        current_meta=raw["current"]
        cursor=(current_meta["generation"],current_meta["stamp"])
        if (self.consumed_native is not None and
                (cursor[0]!=self.consumed_native[0]
                 or cursor[1]<=self.consumed_native[1])):
            raise RecipeStepStop("DATA_INVALID")
        self.consumed_native=cursor
        from rd6018_telemetry import CURRENT_SETPOINT_READBACK_TOLERANCE_A
        # A reported CV regulator code is not freely decaying current if
        # measured acceptance is still indistinguishable from the Iset clamp.
        # This is the established RD readback resolution, not a new battery
        # chemistry threshold.
        return (vals["regulation_code"]==0
                and vals["set_current_readback_v2"]-vals["current"]
                    > CURRENT_SETPOINT_READBACK_TOLERANCE_A + 1e-9)

    def decide(self, *, session, voltage_v: float, current_a: float,
               native_live=None, now_monotonic: float | None = None,
               now_s: float | None = None):
        if (session.restored_inactive
                or session.identity.session_id != self.session_id
                or session.recipe.digest != self.recipe_digest
                or session.state.pending is not None
                or session.state.completed):
            raise RecipeStepStop("SAFETY_STOP")
        program = self.review.program
        # The exact method must define the voltage context and current tail.
        if program is None or program.endpoint_voltage_lower_v is None:
            raise RecipeStepStop("DATA_INVALID")
        if now_monotonic is None:
            raise RecipeStepStop("DATA_INVALID")
        native_cv=self._prove_native_cohort(
            native_live,now_monotonic=now_monotonic,
            voltage_v=voltage_v,current_a=current_a)
        if callable(self.observation_from_owner):
            # Preserve accepted external evidence providers. Their types and
            # bounds still pass the original physical FINISH decision owner.
            observation = self.observation_from_owner()
        else:
            step = session.state.step
            if (step is None or step.step_index != 0
                    or type(now_s) not in (int,float)):
                raise RecipeStepStop("DATA_INVALID")
            from rd6018_telemetry import finite_float
            temperature = finite_float(native_live.get("temp_ext"))
            if temperature is None:
                raise RecipeStepStop("DATA_INVALID")
            try:
                observation = self.native_window.observe(
                    program=program,step_entered_s=step.entered_at_s,
                    energization_lower_bound_s=self.energization_lower_bound_s,
                    now_s=now_s,voltage_v=voltage_v,current_a=current_a,
                    temp_c=temperature,native_cv=native_cv,
                    through_off_upper_s=self.physical_off_upper_s,
                    physical_guard_proven=self.physical_guard_proven,
                    native_protections_qualified=(
                        qualify_native_finish_protections(
                            native_live,program=program,
                            now_monotonic=now_monotonic,
                            expected_generation=self.consumed_native[0],
                            expected_stamp=self.consumed_native[1],
                        )
                    ),
                )
            except ValueError as exc:
                raise RecipeStepStop("DATA_INVALID") from exc
        decision = decide_finish(program, observation)
        if decision.disposition not in (
                FinishDisposition.OBSERVE, FinishDisposition.REQUEST_OFF_ENDPOINT):
            raise RecipeStepStop(
                "LIMIT_STOP" if decision.disposition is FinishDisposition.REQUEST_OFF_LIMIT
                else "SAFETY_STOP" if decision.disposition is FinishDisposition.REQUEST_OFF_SAFETY
                else "DATA_INVALID")
        # A typed observation cannot stand in for what this session actually
        # measured. Disagreement invalidates the transition, not just HMI.
        if (observation.voltage_v != float(voltage_v)
                or observation.current_a != float(current_a)):
            raise RecipeStepStop("DATA_INVALID")
        step=session.state.step
        if step is None or not 0 <= step.step_index < len(session.recipe.steps):
            raise RecipeStepStop("SAFETY_STOP")
        if step.step_index == 0:
            # FINISH OBSERVE is intentionally withheld from the generic
            # current_lte engine: that must never evade its finite deadline.
            # Use the SAME persisted step clock, not the advisory wall dose
            # supplied by a synthetic or restarted independent observer.
            from math import isfinite
            timeout=session.recipe.steps[0].get("timeout_seconds")
            if (type(now_s) not in (int,float) or not isfinite(now_s)
                    or timeout is None or now_s < step.entered_at_s):
                raise RecipeStepStop("DATA_INVALID")
            if now_s-step.entered_at_s >= timeout:
                raise RecipeStepStop("LIMIT_STOP")
        if step.step_index != 0:
            # At OFF/WAIT the ordinary existing recipe owner handles new
            # R18 verification and final state. Do not request second ON.
            return None
        if self.endpoint_off_requested:
            raise RecipeStepStop("SAFETY_STOP")
        if decision.disposition is FinishDisposition.OBSERVE:
            return False
        if not (native_cv and observation.free_cv_qualified and
                observation.current_a <= program.endpoint_current_upper_a and
                observation.voltage_v >= program.endpoint_voltage_lower_v):
            raise RecipeStepStop("DATA_INVALID")
        self.endpoint_off_requested = True
        return True


def requires_physical_finish_admission(recipe: Recipe) -> bool:
    """Detect FINISH-like current-tail endpoint even after Studio rename/copy.

    Source labels/digests aren't a safety boundary: the same voltage/current
    condition can be copied into an arbitrary generic recipe ID. Without a
    reviewed manufacturer FINISH stage owner, an observed I <= I-tail is NOT
    enough to authorize physical terminal ON/OFF. Keep offline edit/preview,
    hold physical START for *any* current-tail driven SET transition.
    """
    if not isinstance(recipe, Recipe):
        raise ValueError("canonical_step_recipe_required")
    return (recipe.recipe_id.startswith("finish_") or any(
        step["action"] == "set" and "current_lte" in step["until"]
        for step in recipe.steps))


def make_reviewed_finish_recipe(review: ManufacturerFinishReview, *,
                                battery, recipe_id: str, version: int,
                                max_voltage_v: float,
                                max_current_a: float) -> Recipe:
    """Use exactly the existing immutable recipe and conditional timeout DSL.

    The timeout is bounded by the manufacturer's reviewed wall-clock ceiling,
    but the normal recipe predicate alone is NOT sufficient for FINISH. A
    FinishExistingOwner must separately approve its endpoint on every tick.
    """
    if (not isinstance(review, ManufacturerFinishReview)
            or not review.for_battery(battery)
            or review.requirement is not FinishRequirement.SEPARATE_FINISH_REQUIRED
            or not isinstance(review.program, FinishProgram)
            or review.program.endpoint_voltage_lower_v is None):
        raise ValueError("exact_model_review_with_endpoint_required")
    p=review.program
    if (p.voltage_setpoint_v > max_voltage_v
            or p.current_setpoint_a > max_current_a):
        raise ValueError("finish_outside_active_chemical_envelope")
    recipe = parse_recipe({
        "id": recipe_id, "version": version,
        "steps": [
            {"action": "set",
             "params": {"voltage_v": p.voltage_setpoint_v,
                        "current_a": p.current_setpoint_a},
             "until": {"current_lte": p.endpoint_current_upper_a},
             "timeout_seconds": p.max_wall_s},
            {"action": "off", "params": {}, "until": {"after_seconds": 1.0}},
        ],
    }, max_voltage_v=max_voltage_v, max_current_a=max_current_a)
    return recipe


__all__ = ["FinishExistingOwner", "make_reviewed_finish_recipe",
           "requires_physical_finish_admission"]
