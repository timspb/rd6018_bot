"""D34 composition adapter to the original D18 preparation producers.

No independent evidence is invented here. The deployed metrology owner supplies
read-only model and isolation review callbacks; the existing D063 database is
opened read-only. No second charge/discharge controller or physical command.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Callable
from pathlib import Path
from typing import Any
import sqlite3

from pb_domain import ChargeIntent
from runtime.charge.evidence.manufacturer_finish_review import FinishRequirement
from runtime.discharge.postcharge_rest import PostChargeRestMethod
from runtime.discharge.charge_preparation import ReviewedFullChargePreparation


@dataclass(frozen=True)
class CapacityPreparationSources:
    independent_model_review: Callable | None
    independent_method_review: Callable | None
    isolation_review: Callable
    comparison_review: Callable | None = None

    def supports(self, requirement):
        return callable(self.isolation_review) and callable(
            self.independent_model_review if requirement is FinishRequirement.MAIN_ONLY
            else self.independent_method_review)


@dataclass(frozen=True)
class CapacityPreparationLeg:
    charge_stage_id: str
    rest_stage_id: str
    load_stage_id: str
    rest_method: PostChargeRestMethod
    discharge_profile: Any


@dataclass(frozen=True)
class CapacityPreparationBinding:
    legs: tuple[CapacityPreparationLeg,...]
    review: Any
    sources: CapacityPreparationSources

    def for_charge(self,stage_id):
        return next((x for x in self.legs if x.charge_stage_id==stage_id),None)

    def for_rest(self,stage_id):
        return next((x for x in self.legs if x.rest_stage_id==stage_id),None)

    def for_load(self,stage_id):
        return next((x for x in self.legs if x.load_stage_id==stage_id),None)

    # Compatibility for the original single-capacity REST fixture.
    @property
    def charge_stage_id(self):
        return self.legs[0].charge_stage_id

    @property
    def rest_stage_id(self):
        return self.legs[0].rest_stage_id

    @property
    def load_stage_id(self):
        return self.legs[0].load_stage_id

    @property
    def rest_method(self):
        return self.legs[0].rest_method


async def preflight_capacity_preparation(app,pending,program,*,started_at_s):
    stages=program["stages"]
    loads=[i for i,s in enumerate(stages) if s["operation"]=="capacity"]
    if not loads:
        return None
    if pending.intent is not ChargeIntent.NORMAL:
        raise ValueError("CAPACITY requires supported original NORMAL preparation")
    from runtime.charge.programs.research_method_bindings import deserialize_reviewed_d18
    legs=[]
    expected_scope=None
    for index in loads:
        if index<2:
            raise ValueError("CAPACITY needs explicit charge/REST")
        charge,rest,load=stages[index-2:index+1]
        if (charge["operation"] not in ("native","finish")
                or any(s["max_visits"]!=1 for s in (charge,rest,load))
                or charge["transitions"]!=[{"to":rest["id"]}]
                or rest["transitions"]!=[{"to":load["id"]}]):
            raise ValueError("CAPACITY requires original model charge and matching REST route")
        pinned=program["bindings"].get(rest["id"],{})
        if pinned.get("kind")!="rest":
            raise ValueError("CAPACITY requires a pinned reviewed REST method")
        method=PostChargeRestMethod(**pinned["document"])
        profile=deserialize_reviewed_d18(program["bindings"][load["id"]]["document"])
        if profile.max_preparation_age_s is None or profile.cc_current_tolerance_a is None:
            raise ValueError("CAPACITY method needs reviewed start age and CC tolerance")
        scope=("default" if charge["operation"]=="finish" else
               f'native:{charge["recipe"]["name"]}:{charge["recipe"]["version"]}')
        if expected_scope is None:
            expected_scope=scope
        if scope!=expected_scope:
            raise ValueError("CAPACITY repeated model charge identity changed")
        legs.append(CapacityPreparationLeg(
            charge["id"],rest["id"],load["id"],method,profile))
    if len(legs)>1:
        # Repeated model charge/FINISH uses the SAME original Native and
        # D08 manufacturer owner, with separately fenced Step journals.
        from application.research_native_reentry import normal_recharge_stage
        if not normal_recharge_stage(program) or any(
                stages[i-2]["operation"] not in ("native","finish") for i in loads):
            raise ValueError("repeated CAPACITY needs original model charge re-entry")
        if any(leg.discharge_profile!=legs[0].discharge_profile
               or leg.rest_method!=legs[0].rest_method for leg in legs[1:]):
            raise ValueError("repeated CAPACITY requires comparable pinned protocols")
    from battery_registry import latest_service_review
    from application.recipe_policy import chemistry_for_profile
    current=await latest_service_review(
        pending.battery_id,intent=ChargeIntent.NORMAL,
        recipe_scope=expected_scope)
    if (current is None or current.current is not True
            or current.intent is not ChargeIntent.NORMAL
            or current.recipe_scope!=expected_scope
            or current.reviewed_at>started_at_s
            or current.identity.battery_id!=pending.battery_id
            or current.identity.chemistry is not chemistry_for_profile(pending.profile)
            or abs(current.identity.nominal_capacity_ah-pending.capacity_ah)>1e-9
            or current.evidence.dangerous_defect is True):
        raise ValueError("CAPACITY requires exact current NORMAL battery review")
    model=current.evidence.manufacturer_finish_review
    requirement=(FinishRequirement.SEPARATE_FINISH_REQUIRED if expected_scope=="default"
                 else FinishRequirement.MAIN_ONLY)
    if (model is None or not model.for_battery(current.identity)
            or model.requirement is not requirement):
        raise ValueError("CAPACITY requires exact model charge method")
    sources=getattr(app,"_research_capacity_sources",None)
    if not isinstance(sources,CapacityPreparationSources) or not sources.supports(requirement):
        raise ValueError("CAPACITY independent model/isolation source unavailable")
    return CapacityPreparationBinding(tuple(legs),current,sources)


async def current_capacity_review(binding):
    from battery_registry import latest_service_review
    record=await latest_service_review(
        binding.review.identity.battery_id,intent=binding.review.intent,
        recipe_scope=binding.review.recipe_scope)
    return record if record==binding.review and record.current is True else None


async def qualify_original_model_charge(host,terminal):
    """Call the original MAIN_ONLY or separate FINISH producer before PREP."""
    binding=getattr(host,"_research_capacity_binding",None)
    if binding is None:
        return None
    review=await current_capacity_review(binding)
    if review is None:
        return None
    from runtime.charge.persistence import SESSION_FILE,read_canonical_session
    recorded=read_canonical_session(Path(SESSION_FILE))
    if (recorded is None or recorded.get("normal_terminal_off_observed_v1")!=terminal
            or recorded.get("v2_trace_session_id")!=host._v2_trace_session_id):
        return None
    if review.evidence.manufacturer_finish_review.requirement is FinishRequirement.MAIN_ONLY:
        from application.main_only_charge_completion import qualify_main_only_full_charge
        evidence=getattr(host,"_research_capacity_main_endpoint",None)
        if evidence is None:
            return None
        endpoint,sid,stamp=evidence
        native=host._research_native_stage_binding
        if not native.started_wall_s<=stamp<=terminal["observed_at_s"]:
            return None
        result=await qualify_main_only_full_charge(
            battery=review.identity,terminal_session=recorded,current_review=review,
            endpoint=endpoint,endpoint_trace_session_id=sid,endpoint_observed_at_s=stamp,
            independent_model_review=binding.sources.independent_model_review)
        if result is None:
            return None
        for event in host._research_sequence_cursor.research_stage_history:
            previous=(event.get("observed") or {}).get("full_charge_preparation")
            if previous and (previous["physical_off_reference"]==result.physical_off_reference
                    or previous["completed_at_s"]>=result.completed_at_s):
                return None
        return result
    from application.separate_finish_charge_completion import qualify_separate_finish_full_charge
    finish=getattr(host,"_research_capacity_finish_binding",None)
    result=getattr(host,"_research_finish_completion",None)
    if finish is None or result is None:
        return None
    approved=await qualify_separate_finish_full_charge(
        battery=review.identity,terminal_main=recorded,current_review=review,
        finish_owner=finish.manufacturer_finish_owner,finish_session=finish.session,
        finish_off_reference=terminal["off_witness"],
        finish_off_observed_at_s=terminal["observed_at_s"],
        independent_method_review=binding.sources.independent_method_review,
        main_off_reference=result.main_off_witness)
    if approved is None:
        return None
    for event in host._research_sequence_cursor.research_stage_history:
        previous=(event.get("observed") or {}).get("full_charge_preparation")
        if previous and (previous["physical_off_reference"]==approved.physical_off_reference
                         or previous["completed_at_s"]>=approved.completed_at_s):
            return None
    return approved


async def qualify_original_capacity_rest(host,charge,*,now_s):
    """Use D063's actual existing journal; a missing interval is not success."""
    binding=getattr(host,"_research_capacity_binding",None)
    if (binding is None or not isinstance(charge,ReviewedFullChargePreparation)
            or charge.charge_session_reference!=host._v2_trace_session_id
            or await current_capacity_review(binding) is None):
        return None
    import aiosqlite
    import database
    from application.postcharge_rest_completion import qualify_recorded_postcharge_rest
    path=Path(database.DB_PATH).resolve().with_name("voltage_relaxation.db")
    if not path.is_file() or path.is_symlink():
        return None
    cursor=host._research_sequence_cursor
    leg=binding.for_rest(cursor.plan.steps[cursor.position].reference)
    if leg is None:
        return None
    method=leg.rest_method
    # The independent owner receives the exact method and charge, not merely
    # a battery identifier that could validate a different REST protocol.
    def review_isolation(battery_id,session_id,started,last):
        return binding.sources.isolation_review(
            battery_id,session_id,started,last,method,charge)
    try:
        async with aiosqlite.connect(path.as_uri()+"?mode=ro",uri=True) as db:
            rest=await qualify_recorded_postcharge_rest(
                db,charge=charge,model_rest_method_reference=method.method_reference,
                minimum_rest_s=method.minimum_rest_s,
                maximum_battery_temp_span_c=method.maximum_battery_temp_span_c,
                maximum_reported_rest_current_a=method.maximum_reported_rest_current_a,
                isolation_review=review_isolation)
    except sqlite3.OperationalError:
        return None
    if rest is None or rest.completed_at_s>now_s:
        return None
    load=next(s.program for s in host._research_sequence_cursor.plan.steps
              if s.reference==leg.load_stage_id)
    if load.max_preparation_age_s is None or now_s-rest.completed_at_s>=load.max_preparation_age_s:
        return None
    return rest


def capacity_attempt_matches(cursor,attempt,*,now_s):
    """Match the original D18 pre-ON binding on every actual load tick."""
    from math import isfinite
    charge,rest=cursor.pending_capacity_charge,cursor.pending_capacity_rest
    started=attempt.prepared_start_at_s
    limit=attempt.program.max_preparation_age_s
    return (charge is not None and rest is not None
            and attempt.program==cursor.plan.steps[cursor.position].program
            and attempt.preparation_charge_session_reference==charge.charge_session_reference
            and attempt.preparation_rest_observation_reference==rest.rest_observation_reference
            and type(started) in (float,int) and isfinite(started)
            and started<=now_s and limit is not None and 0<started-rest.completed_at_s<=limit)


def capture_original_main_endpoint(host,result,*,timestamp_s):
    """Retain the typed accepted result from the actual current Native visit."""
    from runtime.charge.evidence.main_endpoint_assessment import MainEndpointStatus
    cursor=host._research_sequence_cursor
    binding=host._research_capacity_binding
    native=getattr(host,"_research_native_stage_binding",None)
    if (native is None or native.session_id!=host._v2_trace_session_id
            or cursor.halted or cursor.position>=len(cursor.plan.steps)
            or cursor.plan.steps[cursor.position].reference!=native.stage_id):
        return
    host._research_capacity_main_endpoint=(
        (result,host._v2_trace_session_id,timestamp_s)
        if result.status is MainEndpointStatus.PROFILE_COMPLETE
        and host.current_stage==host.STAGE_DONE else None)
