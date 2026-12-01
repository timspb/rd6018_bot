"""Read a current exact-model manufacturer FINISH review for normal MAIN.

Read-only: does not authorize an additional phase, chemical SOC/SG claim,
recall an old review, or alter the existing terminal OFF behavior.
"""
from __future__ import annotations

from typing import Any

from pb_domain import ChargeIntent
from runtime.charge.evidence.manufacturer_finish_review import finish_status


async def inspect_main_manufacturer_finish(host: Any, *,
                                           electrical_profile_complete: bool) -> dict:
    def unestablished(reason):
        return {
            "status":"MODEL_METHOD_UNESTABLISHED",
            "reason":reason,
            "electrical_profile_complete":electrical_profile_complete,
            "manufacturer_finish_complete":False,
            "may_actuate":False,
        }
    if (getattr(getattr(host,"_v2_intent",None),"value",
                getattr(host,"_v2_intent",None)) != ChargeIntent.NORMAL.value
            or not getattr(host,"_v2_battery_id",None)):
        return unestablished("normal_current_battery_session_required")
    try:
        from battery_registry import latest_service_review
        from runtime.charge.programs.native_recipe_session import (
            native_selection_for_session,
        )
        selected=native_selection_for_session(
            host,profile=getattr(host,"battery_type",None),
            intent=getattr(host,"_v2_intent",None))
        expected_scope=(f"native:{selected.name}:{selected.version}"
                        if selected is not None else "default")
        current=await latest_service_review(host._v2_battery_id)
        if (current is None or current.current is not True
                or current.intent is not ChargeIntent.NORMAL
                or current.recipe_scope != expected_scope
                or current.identity.battery_id != host._v2_battery_id):
            return unestablished("exact_current_normal_review_required")
        from application.recipe_policy import chemistry_for_profile
        if chemistry_for_profile(host.battery_type) is not current.identity.chemistry:
            return unestablished("reviewed_battery_chemistry_mismatch")
        result=finish_status(
            current.evidence.manufacturer_finish_review,
            current.identity,
            electrical_profile_complete=electrical_profile_complete)
        if result.get("reviewed_numeric_program_present") is True:
            # Even a complete finite numeric review is NOT a physical grant.
            result["numeric_program_source"] = (
                current.evidence.manufacturer_finish_review.program.source_reference)
            result["numeric_program_authorized"] = False
        return {**result,"review_id":current.review_id,
                "source":"CURRENT_BATTERY_SERVICE_REVIEW",
                "battery_id":current.identity.battery_id,
                "current_active_exposure_proven":False}
    except Exception:
        return unestablished("manufacturer_finish_source_unavailable")


__all__=["inspect_main_manufacturer_finish"]
