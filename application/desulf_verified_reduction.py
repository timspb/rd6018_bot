"""P09: verified one-way DESULF current reduction *inside* existing port owner.

Invoked only by ExecutionPort.execute_controller_actions under its existing
GuardExecutionOwnerLock. This is a bounded subtransaction, not a second output
owner, scheduler, monitor or persistence mechanism.

No voltage/current increase, stage change, turn-on, arbitrary mode setting or
new numeric profile. Readback must be fresh Native from the same connection.
A setter error/ambiguous outcome requests emergency OFF; no positive receipt
is returned without post-write Native evidence.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from math import isfinite
from collections.abc import Mapping

from runtime.charge.strategy.main_current_guard import READBACK_TOLERANCE_A
from application.main_guard_transaction import (
    _positive_on_snapshot, POSTWRITE_CONVERGENCE_S, POSTWRITE_POLL_S,
)


@dataclass(frozen=True)
class ReductionReceipt:
    verified: bool
    off_confirmed: bool
    reason: str
    containment_attempted: bool = False


def _number(value):
    if type(value) not in (int,float) or not isfinite(value):
        return None
    return float(value)


def _stamp(live):
    meta = live.get("_meta") if isinstance(live, Mapping) else None
    row = meta.get("set_current_readback_v2") if isinstance(meta, Mapping) else None
    if (not isinstance(row, Mapping)
            or row.get("source") != "esp_native_api"
            or row.get("source_key") != "configured_current"
            or row.get("native_type") != "SensorState"
            or row.get("status") != "ok"):
        return None
    generation = row.get("connection_generation")
    device_id, sensor_key = row.get("device_id"), row.get("key")
    stamp = _number(row.get("subscription_timestamp_monotonic"))
    if (type(generation) is not int or generation <= 0
            or type(device_id) is not int or type(sensor_key) is not int
            or stamp is None or stamp <= 0):
        return None
    return generation, device_id, sensor_key, stamp


async def apply_verified_desulf_reduction(port, actions, *, max_stage_current_a):
    """One existing-port physical action; NEVER called by policy/diagnosis/UI."""
    metadata = actions.get("desulf_verified_current_reduction")
    expected = actions.get("set_current")
    old = _number(metadata.get("original_current_a")) if isinstance(metadata, Mapping) else None
    target = _number(metadata.get("target_current_a")) if isinstance(metadata, Mapping) else None
    bound = _number(max_stage_current_a)
    controller = getattr(getattr(port, "app", None), "charge_controller", None)
    from runtime.charge.strategy.main_current_guard import HARDWARE_CURRENT_FLOOR_A
    from application.guard_execution_owner_lock import GuardExecutionOwnerLock
    lock = getattr(port, '_guard_owner_lock', None)
    if (not isinstance(lock, GuardExecutionOwnerLock)
            or not lock.locked()
            or lock.owner_task is not asyncio.current_task()):
        return ReductionReceipt(False, False, 'p09_existing_owner_lock_required')
    if (not isinstance(metadata, Mapping)
            or target is None or old is None or bound is None
            or target < HARDWARE_CURRENT_FLOOR_A
            or target >= old - READBACK_TOLERANCE_A
            or target > bound
            or _number(expected) != target
            or any(k in actions for k in ("set_voltage", "turn_off", "turn_on", "emergency_stop"))
            or controller is None
            or getattr(controller, "current_stage", None) != metadata.get("stage")
            or getattr(controller, "_v2_trace_session_id", None) != metadata.get("session_id")
            or getattr(controller, "_v2_battery_id", None) != metadata.get("battery_id")
            or not str(metadata.get("recipe_scope", "")).startswith("native:")):
        return ReductionReceipt(False, False, "p09_operation_identity_or_envelope_invalid")

    # One current, independently valid canonical native recipe + service
    # review, not merely a caller-supplied string tagged "P09".
    from runtime.charge.evidence.service_assessment import SessionServiceReview
    from runtime.charge.programs.native_recipe_session import (
        NativeRecipeSessionSelection, native_target_parameters,
    )
    review = getattr(controller, "_service_review_binding", None)
    selection = getattr(controller, "_native_recipe_session_selection", None)
    if (not isinstance(review, SessionServiceReview)
            or not isinstance(selection, NativeRecipeSessionSelection)
            or review.session_id != metadata["session_id"]
            or review.battery_id != metadata["battery_id"]
            or review.scope != metadata["recipe_scope"]
            or review.scope != f"native:{selection.name}:{selection.version}"):
        return ReductionReceipt(False, False, "p09_native_session_review_missing")
    try:
        pinned = native_target_parameters(controller, "DESULFATION")
        capacity = _number(controller.ah_capacity)
        if (capacity is None or capacity <= 0
                or pinned.get("lower_current_c_rate") is None
                or pinned.get("cc_boundary_v") is None
                or pinned.get("current_c_rate") is None
                or pinned.get("base_voltage_v") is None
                or abs(capacity*pinned["lower_current_c_rate"] - target)
                    > READBACK_TOLERANCE_A
                or capacity*pinned["current_c_rate"] < old-READBACK_TOLERANCE_A):
            return ReductionReceipt(False, False, "p09_native_workpoint_binding_invalid")
        from application.start_service_review import revalidate_bound_service_review
        if await revalidate_bound_service_review(controller) is not None:
            return ReductionReceipt(False, False, "p09_review_superseded")
    except Exception:
        return ReductionReceipt(False, False, "p09_current_review_unavailable")

    # Safety is already mandatory/independent, and the existing Guard owner
    # separately proves Native fresh status, Output ON and current Iset.
    try:
        before = await port.read_live()
        measured, programmed = _positive_on_snapshot(before)
        marker = _stamp(before)
        if marker is None or abs(programmed - old) > READBACK_TOLERANCE_A:
            return ReductionReceipt(False, False, "p09_original_native_readback_unproven")
    except Exception:
        return ReductionReceipt(False, False, "p09_preflight_unavailable")

    write_invoked = False
    try:
        write_invoked = True
        if not await port.program_current(target):
            raise RuntimeError("p09_current_setter_rejected")
        deadline = asyncio.get_running_loop().time() + POSTWRITE_CONVERGENCE_S
        while True:
            after = await port.read_live()
            now_i, actual = _positive_on_snapshot(after)
            next_marker = _stamp(after)
            if next_marker is None or next_marker[:3] != marker[:3]:
                raise RuntimeError("p09_native_epoch_changed")
            if (next_marker[3] > marker[3]
                    and abs(actual - target) <= READBACK_TOLERANCE_A
                    and now_i <= target + READBACK_TOLERANCE_A):
                return ReductionReceipt(True, False, "p09_native_current_reduction_verified")
            if asyncio.get_running_loop().time() >= deadline:
                raise RuntimeError("p09_new_native_readback_not_confirmed")
            await asyncio.sleep(POSTWRITE_POLL_S)
    except asyncio.CancelledError:
        # The setter may already have reached the PSU. Cancellation cannot
        # silently leave an active source at an unknown current.
        if write_invoked:
            from application.desulf_off_containment import contain_and_confirm_existing_port
            off = await contain_and_confirm_existing_port(port)
            if not off:
                port.session_recovery_guard.quarantine(
                    "desulf_p09_cancelled_current_unconfirmed_off")
        raise
    except Exception:
        if not write_invoked:
            return ReductionReceipt(False, False, "p09_no_write")
        from application.desulf_off_containment import contain_and_confirm_existing_port
        off_proven = await contain_and_confirm_existing_port(port)
        return ReductionReceipt(False, off_proven,
                                "p09_postwrite_uncertain_native_off_" +
                                ("verified" if off_proven else "unconfirmed"),
                                containment_attempted=True)
