"""Re-enter the original Native NORMAL owner after a completed load.

The D18 cursor and canonical session identity remain the same. No second
START, controller, lease, or independent hardware operation is introduced.
"""
from __future__ import annotations

from runtime.discharge.cdc_interlock import InterlockFacts,OutputState,ChargePath


def normal_recharge_stage(program):
    stages=program["stages"]
    from application.research_mix_existing_owner import reviewed_mix_pair
    mix=reviewed_mix_pair(program)
    mix_native_id=mix[0]["id"] if mix is not None else None
    # A separately reviewed RECOVERY Native belongs to the original MIX
    # owner, not to the normal charge/recharge chain.
    natives=[s for s in stages if s["operation"]=="native"
             and s["id"]!=mix_native_id]
    if len(natives)<2:
        return None
    # This selector is only the existing Native re-entry adapter, not an
    # exhaustive global D18 composition validator. Manufacturer FINISH is
    # permitted directly after each Native when the ORIGINAL D08 owner is
    # independently bound; unrelated operations remain governed by their
    # existing typed preflight and original physical operation owners.
    from application.research_finish_existing_owner import reviewed_finish_pairs
    finish_pairs=reviewed_finish_pairs(program)
    finish_by_native={native["id"]:finish["id"] for native,finish in finish_pairs}
    if finish_by_native and len(finish_by_native)!=len(natives):
        raise ValueError("model FINISH must follow each reviewed Native segment")
    first=natives[0]
    if any(s["recipe"]!=first["recipe"] or s["max_visits"]!=1
           or s.get("completion") is not None for s in natives):
        raise ValueError("Native recharge requires distinct complete pinned model visits")
    # A positive model charge/REST/CAPACITY block is a single unbranchable
    # itinerary. It may repeat for a reproducibility/after-treatment comparison.
    # No implicit jumps between tests and no fresh human START.
    from runtime.charge.programs.research_postload_step import postload_step_ids
    for charge in natives[1:]:
        intervening=postload_step_ids(program,charge["id"])
        if intervening is None:
            from runtime.charge.programs.research_postdesulf_main import (
                postdesulf_main_stages,
            )
            after_desulf=postdesulf_main_stages(program,charge["id"])
            if after_desulf is None:
                from runtime.charge.programs.research_postmix_main import (
                    postmix_main_stages,
                )
                if postmix_main_stages(program, charge["id"]) is None:
                    from runtime.charge.programs.research_postload_function_recharge import (
                        postload_function_recharge_stages,
                    )
                    if postload_function_recharge_stages(
                            program, charge["id"]) is None:
                        raise ValueError(
                            "Native recharge needs original CAPACITY, retired DESULF, physical MIX or reviewed LOAD_TEST")
            continue
        j=stages.index(charge)
        k=j-len(intervening)-1
        if (k<2 or stages[k-1]["operation"]!="rest"
                or (stages[k-2]["operation"]!="native"
                    and not (k>=3
                             and stages[k-2]["operation"]=="finish"
                             and stages[k-3]["operation"]=="native"))):
            raise ValueError("Native recharge requires a complete model charge/REST/CAPACITY ancestor")
    last=stages.index(natives[-1])
    if any(s["operation"] in ("capacity","bw_discharge")
           for s in stages[last+1:]):
        raise ValueError("final charge required after last CAPACITY")
    return tuple(natives[1:])


async def prepare_original_charge_path(host,port):
    """The original paired owner moves contacts but does not enable RD."""
    from application.research_discharge_handoff import requires_paired_owner
    if not requires_paired_owner(host):
        return True
    owner=getattr(host,"_research_discharge_owner",None)
    if (getattr(owner,"port",None) is not port
            or getattr(owner,"physical_acceptance_proven",False) is not True
            or not callable(getattr(owner,"prepare_charge_path",None))):
        raise ValueError("original paired charge path unavailable")
    facts=await owner.prepare_charge_path()
    return (isinstance(facts,InterlockFacts)
            and facts.rd is OutputState.OFF and facts.bw is OutputState.OFF
            and facts.path is ChargePath.CLOSED and facts.charge_path_ready is True
            and facts.fresh is True and facts.safety_ok is True and facts.admitted is True)


async def original_charge_path_still_ready(host,port,*,output_is_on):
    """Observe the already selected charge path while the original owner runs."""
    from application.research_discharge_handoff import requires_paired_owner
    if not requires_paired_owner(host):
        return True
    owner=getattr(host,"_research_discharge_owner",None)
    if (getattr(owner,"port",None) is not port
            or getattr(owner,"physical_acceptance_proven",False) is not True
            or not callable(getattr(owner,"read_charge_path",None))):
        return False
    facts=await owner.read_charge_path()
    return (isinstance(facts,InterlockFacts)
            and type(output_is_on) is bool
            and facts.rd is (OutputState.ON if output_is_on else OutputState.OFF)
            and facts.bw is OutputState.OFF
            and facts.path is ChargePath.CLOSED and facts.charge_path_ready is True
            and facts.fresh is True and facts.safety_ok is True and facts.admitted is True)


def retain_original_main_guard_after_terminal(host,*,now_monotonic):
    guard=getattr(host,"_main_current_guard",None)
    if guard is None:
        return
    if guard.pending is not None or guard.fault is not None:
        raise ValueError("original MAIN guard unresolved at terminal OFF")
    kept,_=guard.observe(now_s=now_monotonic,output_on=False,
                        measured_current_a=None,fresh=True,stage="OTHER",
                        battery_id=host._v2_battery_id)
    if (kept.fault is not None or kept.pending is not None
            or kept.hardware_limit_a!=guard.hardware_limit_a):
        raise ValueError("original MAIN guard cannot retain resolved ceiling")
    host._main_current_guard=kept


def initialize_original_recharge(host,stage,program,*,now_s,ah):
    """New local charging visit, not a new outer session or reset of protection."""
    recharge=normal_recharge_stage(program)
    if recharge is None or stage["id"] not in {s["id"] for s in recharge}:
        return
    cursor=host._research_sequence_cursor
    if (not cursor.research_stage_history
            or cursor.pending_capacity_charge is not None
            or cursor.pending_capacity_rest is not None
            or getattr(host,"_research_native_stage_binding",None) is not None
            or getattr(host,"_research_native_enable_pending",None) is not None
            or host.current_stage!=host.STAGE_PREP):
        raise ValueError("original recharge requires retired preceding visit")
    from runtime.charge.programs.research_postload_step import original_capacity_step_boundary
    after_capacity=original_capacity_step_boundary(
        program,cursor.research_stage_history,
        cursor.completed_discharge_sessions,stage["id"],
        session_id=host._v2_trace_session_id)
    from runtime.charge.programs.research_postdesulf_main import (
        original_desulf_main_boundary,
    )
    method_reviews=getattr(host,"_research_method_reviews",None)
    after_desulf=original_desulf_main_boundary(
        program,cursor.research_stage_history,stage["id"],
        session_id=host._v2_trace_session_id,
        method_reviews=[m.to_document() for m in method_reviews]
        if method_reviews is not None else None)
    from runtime.charge.programs.research_postmix_main import (
        original_postmix_main_boundary,
    )
    after_mix = original_postmix_main_boundary(
        program, cursor.research_stage_history, stage["id"],
        session_id=host._v2_trace_session_id,
        method_reviews=[m.to_document() for m in method_reviews]
        if method_reviews is not None else None)
    from runtime.charge.programs.research_postload_function_recharge import (
        original_postload_function_recharge_boundary,
    )
    after_load_function=original_postload_function_recharge_boundary(
        program,cursor.research_stage_history,
        cursor.completed_discharge_sessions,stage["id"],
        session_id=host._v2_trace_session_id,
        method_reviews=[m.to_document() for m in method_reviews]
        if method_reviews is not None else None)
    if (after_capacity is None and after_desulf is None
            and after_mix is None and after_load_function is None):
        raise ValueError(
            "original recharge requires physical D18 FULL, retired DESULF, MIX or reviewed LOAD_TEST")
    from runtime.charge.persistence import read_canonical_session,SESSION_FILE
    from application.research_program_checkpoint import SESSION_KEY
    durable=read_canonical_session(SESSION_FILE) or {}
    checkpoint=durable.get(SESSION_KEY,{})
    if (checkpoint.get("session_id")!=host._v2_trace_session_id
            or checkpoint.get("current_stage")!=stage["id"]
            or checkpoint.get("stage_results")!=list(cursor.research_stage_history)
            or checkpoint.get("halted") is not False):
        raise ValueError("original recharge preceding visit not durably retired")
    guard=getattr(host,"_main_current_guard",None)
    from runtime.charge.strategy.main_guard_session import GUARD_KEY,read_guard
    record=durable.get(GUARD_KEY)
    if (guard is None)!=(record is None):
        raise ValueError("original MAIN guard missing before recharge")
    if guard is not None:
        # Retain the same resolved ratchet. No upward reset or pending-ACK
        # retirement is inferred from a new stage name.
        _,revision=read_guard(durable,session_id=host._v2_trace_session_id,
                              battery_id=host._v2_battery_id,now_s=now_s)
        if (guard.pending is not None or guard.fault is not None
                or record["snapshot"]!=guard.snapshot()
                or revision!=host._main_current_guard_revision):
            raise ValueError("original MAIN guard unresolved before recharge")
    # Each pinned manufacturer FINISH must have its OWN original Step
    # session/edge watchdog. Retire only a positively completed original
    # FINISH after paired D18 FULL, never erase an active Step identity.
    plans=getattr(host,"_research_finish_visit_plans",None)
    next_finish=plans.for_native(stage["id"]) if plans is not None else None
    retirement=False
    if next_finish is not None:
        from application.research_finish_existing_owner import ResearchFinishResult
        from runtime.charge.programs.research_step_retirement import original_model_finish_step_retired
        current_finish=getattr(host,"_research_finish_completion",None)
        already_retired_after_desulf=(
            (after_desulf is not None or after_mix is not None
             or after_load_function is not None)
            and getattr(host,"_step_recipe_session_identity",None) is None
            and "step_recipe_selection_v1" not in durable
            and any(
                event.get("stage")==current_finish.finish_stage_id
                and event.get("outcome")=="COMPLETED"
                and isinstance(event.get("observed"),dict)
                and isinstance(event["observed"].get("model_finish"),dict)
                and event["observed"]["model_finish"]==
                    current_finish.to_document()
                for event in cursor.research_stage_history)
            if isinstance(current_finish,ResearchFinishResult) else False)
        retirement=(isinstance(current_finish,ResearchFinishResult)
                    and current_finish.session_id==host._v2_trace_session_id
                    and current_finish.watchdog_clear_confirmed is True
                    and getattr(host,"_existing_recipe_execution_binding",None) is None
                    and getattr(host,"_model_finish_watchdog_armed",None) is False
                    and (already_retired_after_desulf
                         or (getattr(host,"_step_recipe_session_identity",None) is not None
                             and original_model_finish_step_retired(durable,durable))))
        if not retirement:
            raise ValueError("previous original manufacturer FINISH not physically retired")
    elif plans is not None:
        raise ValueError("new model charge lacks reviewed FINISH visit plan")
    # Independent charge visit after a qualified physical load OFF:
    # reapply the original model-current ceiling and currently allowed
    # hardware/current cap. The existing ExecutionPort later proves Iset/ON.
    replacement_guard=None
    if guard is not None:
        stage_current=stage["limits"].get("current_a",guard.initial_limit_a)
        cap_current=getattr(host,"_research_cap_current",None)
        if not callable(cap_current):
            raise ValueError("original application hardware current cap unavailable")
        permitted=float(cap_current(min(guard.initial_limit_a,stage_current)))
        next_segment=(f"{guard.session_id}:MAIN:{stage['id']}:"
                      f"{cursor.completed.count(stage['id'])+1}")
        replacement_guard=guard.next_independent_main(
            segment_id=next_segment,allowed_current_a=permitted)
        from runtime.charge.programs.research_main_epoch import independent_main_epoch_evidence
        if not independent_main_epoch_evidence(durable,guard,replacement_guard):
            raise ValueError("independent MAIN segment lacks original D18 load proof")
    from runtime.charge.lifecycle import initialize_session
    previous_review=getattr(host,"_service_review_binding",None)
    initialize_session(host,host.battery_type,host.ah_capacity,host.STAGE_PREP,
                       now_s=now_s,clear_session=False)
    host._service_review_binding=previous_review
    if retirement:
        # Original previous Step/FINISH has no remaining pending command,
        # and its positively cleared watchdog is recorded in D18 history.
        # The canonical Step projector separately verifies that history.
        host._step_recipe_session_identity=None
        host._model_finish_bound_plan=None
        host._model_finish_off_pending=False
        host._model_finish_watchdog_attempted=False
        host._model_finish_watchdog_armed=False
        host._model_finish_watchdog_request=None
        host._model_finish_continuation_active=False
        host._model_finish_main_off_witness=None
        host._research_finish_completion=None
        host._model_finish_continuation=next_finish
        host._research_model_finish_plan=next_finish
    if replacement_guard is not None:
        host._main_current_guard=replacement_guard
        # The next original canonical writer advances the revision via
        # attach_guard after independently bound D18 FULL/dual-OFF.
    host._start_ah=host._stage_start_ah=float(ah)
    host._recovery_safe_wait=None
    host._final_safe_wait=None
    host._initialize_shadow_session(started_at=now_s)
    if hasattr(host,"_v2_cooling_pause"):
        from application.production_session_extensions import initialize_production_session_state
        initialize_production_session_state(host)
    host._research_capacity_main_endpoint=None
    host._research_capacity_full_charge=None
    host._research_native_terminal_off=None
    host._research_capacity_finish_binding=None
    host._device_set_voltage=None
    host._device_set_current=None
    host.last_update_time=now_s
    if replacement_guard is not None or retirement:
        # Commit new *independent* MAIN segment and retired previous model
        # FINISH Step selection in canonical PREP while
        # physical RD/BW remain OFF, before original target selection may
        # advance the controller into MAIN. Later ON/SET remains exclusively
        # owned and verified by ExecutionPort, never this adapter.
        host._save_session(float(getattr(host,"_research_last_voltage",0.)),
                           float(getattr(host,"_research_last_current",0.)),float(ah))
