"""Read the exact reviewed flooded MIX purpose for the current MAIN tick.

Uses the existing registry, session binding and pinned Native selection; no
poller, cache, setpoint, independent owner or new authorization token.
An absent/superseded review cannot produce a positive MIX objective.
"""
from __future__ import annotations

from typing import Any

from pb_domain import BatteryChemistry, ChargeIntent
from runtime.charge.evidence.service_assessment import MixObjective, SessionServiceReview
from runtime.charge.programs.native_recipe_session import NativeRecipeSessionSelection


async def read_bound_mix_objective(host: Any) -> MixObjective | None:
    review=getattr(host,"_service_review_binding",None)
    selected=getattr(host,"_native_recipe_session_selection",None)
    profile=getattr(host,"battery_type",None)
    intent=getattr(getattr(host,"_v2_intent",None),"value",
                   getattr(host,"_v2_intent",None))
    if (profile not in {"Ca/Ca","EFB"}
            or intent not in {"recovery","conditioning"}
            or not isinstance(review,SessionServiceReview)
            or not isinstance(selected,NativeRecipeSessionSelection)):
        return None
    if (review.intent!=intent or selected.intent!=intent
            or selected.profile!=profile
            or review.session_id!=getattr(host,"_v2_trace_session_id",None)
            or review.battery_id!=getattr(host,"_v2_battery_id",None)):
        return None
    if review.scope!=f"native:{selected.name}:{selected.version}":
        from application.research_mix_existing_owner import (
            scoped_research_mix_objective,
        )
        if not scoped_research_mix_objective(host,review,selected):
            return None
    try:
        pinned=NativeRecipeSessionSelection.from_document(selected.to_document())
        if pinned.content_sha256!=selected.content_sha256:
            return None
        from battery_registry import latest_service_review
        record=await latest_service_review(
            review.battery_id,intent=ChargeIntent(review.intent),
            recipe_scope=review.scope)
        chemistry={"Ca/Ca":BatteryChemistry.CA_CA,
                   "EFB":BatteryChemistry.EFB}[profile]
        if (record is None or record.current is not True
                or record.review_id!=review.review_id
                or record.recipe_scope!=review.scope
                or record.intent.value!=intent
                or record.identity.battery_id!=review.battery_id
                or record.identity.chemistry is not chemistry
                or abs(record.identity.nominal_capacity_ah
                       -float(getattr(host,"ah_capacity",0)))>1e-9):
            return None
        objective=record.evidence.mix_objective
        return (objective if isinstance(objective,MixObjective)
                and objective.established_for(profile) else None)
    except (ValueError,TypeError,KeyError,AttributeError,OSError):
        return None
    except Exception:
        # Missing DB/unknown backend error cannot create a MIX objective.
        return None


__all__=["read_bound_mix_objective"]
