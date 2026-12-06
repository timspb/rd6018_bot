"""D34 composite stages in the ONE existing charge-session tick and D18 cursor.

Not a new background loop, telemetry reader, command executor or session store.
Every electrical operation is the original recipe owner/ExecutionPort; every
reviewed stage transition is the original D18 SequenceCursor. On any unknown
actuation outcome we stop further commands and ask the original port for OFF.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from application.recipe_existing_session import (
    prepare_existing_recipe_binding,advance_in_existing_session,
    verify_recipe_pause,
)
from application.recipe_execution_adapter import (
    RecipeExecutionIdentity,execute_recipe_action,
)
from application.recipe_session_lifecycle import RecipeSession
from runtime.charge.analytics.research_active_stage import inspect_active_stage
from runtime.charge.programs.recipe_dispatch import PendingAction,ActionReceipt
from runtime.discharge.sequence import (
    SequenceStatus,SequenceCursor,complete_reviewed_step,inspect_sequence,
)
from application.research_program_observation import (
    rd_native_observation,bw_discharge_observation,operator_sg_observation,
)
from runtime.telemetry.accumulator import (
    recovery_exposure_sample,
)


def _stage(host):
    cursor=host._research_sequence_cursor
    if not isinstance(cursor,SequenceCursor) or cursor.plan.research_document_json is None:
        raise ValueError("unbound original D18 research cursor")
    doc=json.loads(cursor.plan.research_document_json)
    step=cursor.plan.steps[cursor.position] if cursor.position<len(cursor.plan.steps) else None
    if step is None:
        return doc,None,0
    visit=Counter(cursor.completed)[step.reference]+1
    return doc,next(s for s in doc["stages"] if s["id"]==step.reference),visit


def _off_evidence(native_live,output_is_on,now):
    try:
        verify_recipe_pause(native_live or {},output_is_on,now_monotonic=now)
        return True
    except Exception:
        return False


async def _off_via_existing_port(host,port,stage,visit,*,reason):
    """Single exact OFF request through the existing recipe ExecutionPort.

    Canonical checkpoint records intent BEFORE any physical command.
    Unknown outcomes latch pending; never replay an OFF as a new stage START.
    """
    if getattr(host,"_research_off_pending",None) is not None:
        raise RuntimeError("previous composite OFF outcome unconfirmed")
    action_id=sha256(json.dumps(
        {"session":host._v2_trace_session_id,"stage":stage["id"],
         "visit":visit,"reason":reason},sort_keys=True).encode()).hexdigest()
    pending=PendingAction("research-stage:"+stage["id"],0,action_id,"off",{})
    host._research_off_pending={
        "action_id":action_id,"stage":stage["id"],"visit":visit,"reason":reason}
    host._save_session(
        float(getattr(host,"_research_last_voltage",0.)),
        float(getattr(host,"_research_last_current",0.)),
        float(getattr(host,"_research_last_ah",0.)))
    identity=RecipeExecutionIdentity(host._v2_trace_session_id,
                                     host._research_trace_id)
    receipt=await execute_recipe_action(
        port=port,pending=pending,identity=identity,
        safety_context=host._research_safety_context,strict_off_proof=True)
    if (not receipt.accepted or not receipt.verified
            or not receipt.output_off
            or not isinstance(receipt.native_off_witness_reference,str)
            or not receipt.native_off_witness_reference.startswith(
                "execution-port-off:")):
        raise RuntimeError("composite physical OFF not independently proved")
    host._research_last_off_receipt=receipt
    host._research_off_pending=None
    host._save_session(
        host._research_last_voltage,host._research_last_current,
        host._research_last_ah)
    return receipt


async def _halt(host,port,reason,*,observed_output_on,requires_off=True):
    """Fail closed without completing a scientific goal or enabling next stage."""
    from dataclasses import replace
    if requires_off:
        from application.research_discharge_handoff import (
            requires_paired_owner,stop_original_paired_owner,
        )
        paired_active=requires_paired_owner(host)
        if paired_active:
            try:
                paired_off=await stop_original_paired_owner(
                    getattr(host,"_research_discharge_owner",None),port)
            except Exception:
                paired_off=False
            if not paired_off:
                reason=str(reason)+"; paired_OFF_unconfirmed"
        try:
            await port.request_verified_off()
        except BaseException:
            pass
        if paired_active and not paired_off:
            # Latch after attempting RD OFF; a persistence failure must not
            # suppress the original emergency command or cursor retirement.
            try:
                port.session_recovery_guard.quarantine("research_paired_OFF_unconfirmed")
            except Exception:
                pass
    # Contain physical Output FIRST. Then use the ORIGINAL recipe STOP
    # journal/ledger owner so no pending DESULF reservation can be replayed.
    binding=getattr(host,"_research_stage_binding",None)
    if binding is not None and getattr(binding,"reviewed_budget",None) is not None:
        try:
            from application.recipe_session_lifecycle import (
                request_durable_recipe_stop,
            )
            await request_durable_recipe_stop(
                binding.session,reason=str(reason),
                state_path=binding.state_path,
                journal_path=binding.journal_path,
                reviewed_budget=binding.reviewed_budget)
        except Exception:
            pass
    cursor=host._research_sequence_cursor
    host._research_sequence_cursor=replace(cursor,halted=True)
    host._research_stage_binding=None
    try:
        host._save_session(
            host._research_last_voltage,host._research_last_current,
            host._research_last_ah)
    except Exception:
        port.session_recovery_guard.quarantine(
            "research_composite_halt_session_save_uncertain")
    return {"turn_off":True,"log_event":"RESEARCH_STOP | "+str(reason),
            "notify":"Составная программа остановлена: "+str(reason)}


async def run_existing_research_tick(
    host:Any,*,port:Any,native_live:dict|None,
    voltage:float,current:float,temp_ext:float|None,ah:float,
    output_is_on:bool|None,now_monotonic:float|None=None,
    now_s:float|None=None,is_cv:bool=False,is_cc:bool|None=None,
    manual_active:bool=False,manual_off_active:bool=False,
    main_sample_transition:bool=False,
)->dict:
    """Called by the existing charge tick UNDER its single execution lock."""
    now=time.monotonic() if now_monotonic is None else float(now_monotonic)
    wall=time.time() if now_s is None else float(now_s)
    host._research_last_voltage=float(voltage)
    host._research_last_current=float(current)
    host._research_last_ah=float(ah)
    cursor=getattr(host,"_research_sequence_cursor",None)
    if cursor is None:
        raise ValueError("original research START absent")
    if cursor.halted:
        return {}
    if getattr(host,"_research_off_pending",None) is not None:
        return await _halt(host,port,"pending_physical_off_reconciliation",
                           observed_output_on=output_is_on)
    if getattr(host,"_research_native_enable_pending",None) is not None:
        return await _halt(host,port,"pending_native_enable_reconciliation",
                           observed_output_on=output_is_on)
    # The ORIGINAL normal owner writes terminal Done *before* an independent
    # Native OFF receipt. During that handoff, the D18 composition stays
    # active even though the lower-level charge method is terminal.
    model_terminal=(getattr(host,"_research_native_stage_binding",None) is not None
                    and host.current_stage==host.STAGE_DONE)
    if ((not host.is_active and not model_terminal)
            or not isinstance(getattr(host,"_research_started_monotonic",None),(int,float))
            or getattr(host,"_v2_trace_session_id",None)!=getattr(
                host,"_research_session_id",None)):
        return await _halt(host,port,"original_session_binding_lost",
                           observed_output_on=output_is_on)
    decision=inspect_sequence(cursor)
    if decision.status is SequenceStatus.FINISHED:
        host.stop(clear_session=False)
        return {"log_event":"RESEARCH_PROGRAM_FINISHED"}
    if decision.status is not SequenceStatus.NEXT_STEP_REVIEW:
        return await _halt(host,port,"research_cursor_unqualified",
                           observed_output_on=output_is_on)
    program,stage,visit=_stage(host)
    scope={"session":host._v2_trace_session_id,"stage":stage["id"],"visit":visit}
    previous=getattr(host,"_research_stage_key",None)
    key=(cursor.position,stage["id"],visit)
    if previous!=key:
        from application.research_r01_existing_owner import is_r01_step
        if is_r01_step(stage):
            host._research_r01_goal_met=False
            host._research_r01_completed=None
        method_reviews=getattr(host,"_research_method_reviews",None)
        from application.research_r01_existing_owner import is_r01_step
        if method_reviews is not None and (
                stage["operation"] in ("native","desulf")
                or is_r01_step(stage)):
            from application.research_method_reviews import (
                recheck_original_method_binding,
            )
            selected=next((m for m in method_reviews
                           if m.stage_id==stage["id"]),None)
            if (selected is None or
                    await recheck_original_method_binding(
                        selected,program) is None):
                return await _halt(host,port,
                    "independent_original_stage_method_review_changed",
                    observed_output_on=output_is_on)
            from application.research_mix_existing_owner import reviewed_mix_pair
            mix_pair=reviewed_mix_pair(program)
            mix_native=(stage["operation"]=="native"
                        and mix_pair is not None
                        and stage["id"]==mix_pair[0]["id"])
            if mix_native and selected.intent in ("recovery","conditioning"):
                # The outer D18 START and immutable programme ID remain
                # unchanged. Only the current ORIGINAL Native method is
                # RECOVERY, with its own immutable review/recipe/MIX target.
                # This method handoff must be after an ORIGINAL independent
                # completed Native physical R18 OFF, never a generic stage
                # number or an arbitrary voltage escalation.
                from runtime.charge.programs.research_normal_mix_boundary import (
                    original_normal_mix_boundary,
                )
                prior=cursor.research_stage_history[-1] if (
                    cursor.research_stage_history) else None
                physical=original_normal_mix_boundary(
                    program,cursor.research_stage_history,stage["id"],
                    reviews=[item.to_document() for item in method_reviews])
                if (prior is None or prior.get("next_stage")!=stage["id"]
                        or physical is None
                        or getattr(host,"_service_review_binding",None)
                           is not None
                        or output_is_on is not False
                        or host.current_stage!=host.STAGE_PREP
                        or getattr(host,"_research_original_start_intent",None)
                           != "normal"):
                    return await _halt(host,port,
                        "original_mixed_method_transition_not_physically_retired",
                        observed_output_on=output_is_on)
                # A preceding reviewed manufacturer's FINISH belongs to
                # the completed NORMAL, not to the next RECOVERY/MIX. Retire
                # only its source-proven original Step identity, never
                # abandon an active D08 watchdog or unfinished recipe.
                from application.research_finish_existing_owner import (
                    reviewed_finish_pair,
                )
                finished=reviewed_finish_pair(
                    program,native_id=physical["stage"])
                if finished is not None:
                    from runtime.charge.persistence import (
                        read_canonical_session,SESSION_FILE,
                    )
                    from runtime.charge.programs.research_step_retirement import (
                        original_model_finish_step_retired,
                    )
                    durable=read_canonical_session(SESSION_FILE) or {}
                    if (not original_model_finish_step_retired(durable,durable)
                            or getattr(host,"_existing_recipe_execution_binding",None)
                               is not None
                            or getattr(host,"_model_finish_watchdog_armed",None)
                               is not False):
                        return await _halt(host,port,
                            "original_manufacturer_FINISH_not_retired_before_MIX",
                            observed_output_on=output_is_on)
                    host._step_recipe_session_identity=None
                    host._model_finish_bound_plan=None
                    host._model_finish_continuation=None
                    host._research_model_finish_plan=None
                    # The canonical original FINISH Step is retired while
                    # the original NORMAL context still owns its immutable
                    # terminal evidence. Only AFTER this original CAS may
                    # the independent Recovery/MIX context be recorded.
                    try:
                        host._save_session(voltage,current,ah)
                    except (ValueError,TypeError,OSError,RuntimeError):
                        return await _halt(host,port,
                            "original_FINISH_step_retirement_checkpoint_unverified",
                            observed_output_on=output_is_on)
                from runtime.charge.evidence.service_assessment import (
                    SessionServiceReview,
                )
                from pb_domain import ChargeIntent,ChargeContext
                from recipe_engine import select_recipe_envelope
                record=await recheck_original_method_binding(
                    selected,program)
                if (record is None
                        or record.condition!=host._v2_condition_before):
                    return await _halt(host,port,
                        "original_MIX_method_review_or_condition_changed",
                        observed_output_on=output_is_on)
                envelope=select_recipe_envelope(ChargeContext(
                    identity=record.identity,intent=ChargeIntent(selected.intent),
                    condition=record.condition))
                host._research_program_outer_intent=host._v2_intent
                host._v2_intent=ChargeIntent(selected.intent)
                host._service_review_binding=SessionServiceReview(
                    selected.review_id,host._v2_trace_session_id,
                    host._v2_battery_id,selected.intent,selected.scope)
                host._research_voltage_ceiling_v=float(
                    envelope.voltage_ceiling_v)
                guard=getattr(host,"_main_current_guard",None)
                if guard is not None:
                    from runtime.charge.strategy.main_current_guard import (
                        GuardError,
                    )
                    try:
                        owner_cap=getattr(host,"_research_cap_current",None)
                        if not callable(owner_cap):
                            raise GuardError("original hardware cap unavailable")
                        current_cap=float(owner_cap(min(
                            guard.initial_limit_a,
                            stage["limits"].get(
                                "current_a",guard.initial_limit_a))))
                        replacement=guard.next_independent_main(
                            segment_id=(f"{guard.session_id}:MAIN:{stage['id']}:"
                                        f"{cursor.completed.count(stage['id'])+1}"),
                            allowed_current_a=current_cap)
                    except (GuardError,ValueError,TypeError):
                        return await _halt(host,port,
                            "original_MIX_new_MAIN_guard_unresolved",
                            observed_output_on=output_is_on)
                    host._main_current_guard=replacement
                host._initialize_shadow_session(started_at=wall)
                # Record the REVIEWED stage-local method and any independent
                # original MAIN Guard epoch in the ONE ORIGINAL atomic writer
                # while RD/BW are physically OFF, before Native can enable.
                try:
                    host._save_session(voltage,current,ah)
                except (ValueError,TypeError,OSError,RuntimeError):
                    return await _halt(host,port,
                        "original_MIX_method_checkpoint_unverified",
                        observed_output_on=output_is_on)
            if stage["operation"]=="desulf" or is_r01_step(stage):
                from runtime.charge.evidence.service_assessment import (
                    SessionServiceReview,
                )
                from pb_domain import ChargeIntent,ChargeContext,BatteryIdentity
                from application.recipe_policy import chemistry_for_profile
                from recipe_engine import select_recipe_envelope
                binding=getattr(host,"_service_review_binding",None)
                if binding is not None:
                    return await _halt(host,port,
                        "previous_original_method_review_still_active",
                        observed_output_on=output_is_on)
                original=await recheck_original_method_binding(selected,program)
                envelope=select_recipe_envelope(ChargeContext(
                    identity=original.identity,
                    intent=ChargeIntent(selected.intent),
                    condition=original.condition))
                if (original is None
                        or stage["operation"]=="desulf" and (
                            original.evidence.desulfation_domain is None
                            or original.evidence.desulfation_domain.max_voltage_v>
                               envelope.voltage_ceiling_v)
                        or is_r01_step(stage) and (
                            original.evidence.reviewed_budget is None
                            or stage["limits"].get("voltage_v",float("inf"))>
                               envelope.voltage_ceiling_v)):
                    return await _halt(host,port,
                        "original_desulf_independent_physical_envelope_absent",
                        observed_output_on=output_is_on)
                host._service_review_binding=SessionServiceReview(
                    selected.review_id,host._v2_trace_session_id,
                    host._v2_battery_id,selected.intent,selected.scope)
                host._research_voltage_ceiling_v=float(
                    envelope.voltage_ceiling_v)
        if stage["operation"] in (
                "step","native","main","finish","mix","desulf",
                "bw_discharge","capacity"):
            # A registry disposition may be superseded after initial START.
            # Reuse the ORIGINAL service review owner before each new power
            # stage; do not make D34's schedule an independent admission.
            from application.start_service_review import revalidate_bound_service_review
            denied=await revalidate_bound_service_review(host)
            if denied is not None:
                return await _halt(host,port,"start_service_review_superseded:"+denied,
                                   observed_output_on=output_is_on)
        capacity_binding=getattr(host,"_research_capacity_binding",None)
        if capacity_binding is not None and stage["operation"] in ("native","finish","capacity"):
            from application.research_capacity_preparation import current_capacity_review
            try:
                review_current=await current_capacity_review(capacity_binding)
            except Exception:
                review_current=None
            if review_current is None:
                return await _halt(host,port,"CAPACITY_model_review_superseded",
                                   observed_output_on=output_is_on)
        host._research_stage_key=key
        host._research_stage_started_monotonic=now
        host._research_stage_started_wall_s=wall
        host._research_stage_samples=[]
        host._research_last_off_receipt=None
        host._research_stage_binding=None
        host._research_stage_exposure_stream=None
        host._research_stage_exposure_summary=None
    elapsed=max(0.,now-host._research_stage_started_monotonic)
    total=max(0.,now-host._research_started_monotonic)
    if total>=program["limits"]["max_total_s"] or elapsed>=stage["limits"]["max_s"]:
        return await _halt(host,port,"declared_research_time_limit",
                           observed_output_on=output_is_on)
    qualified=rd_native_observation(
        native_live or {},now_monotonic=now,**{
        "session_id":scope["session"],"stage_id":scope["stage"],"visit":visit})
    if qualified is not None:
        if stage["operation"] in ("step","native","desulf"):
            # Use canonical qualified original Native exposure/integrator,
            # NEVER the lifetime RD counters or a duplicate accumulator.
            exposure=recovery_exposure_sample(
                native_live or {},
                segment=(scope["session"],scope["stage"],scope["visit"]),
                now_monotonic=now)
            from runtime.telemetry.recovery_exposure_stream import RecoveryExposureStream
            stream=host._research_stage_exposure_stream
            if stream is None:
                stream=RecoveryExposureStream(
                    max_gap_s=stage["limits"].get("max_sample_gap_s",10.))
                host._research_stage_exposure_stream=stream
            stream.observe(exposure)
            report=stream.summary()
            host._research_stage_exposure_summary=report
            if (exposure["valid"] and not exposure["interrupted"]
                    and report["accepted_intervals"]>0):
                qualified["values"]["charge_ah"]=report["estimated_ah"]
                qualified["values"]["charge_wh"]=report["estimated_wh"]
        host._research_stage_samples.append(qualified)
        # Exact stage-only in-memory window, from existing Native callbacks;
        # no new reader or persistent database.
        from application.research_observation_window import scientific_window_horizon
        max_window=scientific_window_horizon(stage)
        host._research_stage_samples=[
            s for s in host._research_stage_samples
            if now-s["timestamp_s"]<=max_window+stage["limits"].get(
                "max_sample_gap_s",10.)]
        # The number of callbacks is not a scientific stop condition. The
        # model-declared analytical horizon and original source freshness
        # bound the retained window; D08 exposure uses its streaming reducer.
    samples=tuple(host._research_stage_samples)
    results={item["stage"]:item["outcome"]
             for item in cursor.research_stage_history}
    off=_off_evidence(native_live,output_is_on,now)
    operation=stage["operation"]
    from application.research_r01_existing_owner import is_r01_step
    r01=is_r01_step(stage)
    was_energized=operation in ("step","main","finish","mix","desulf","native")
    if (not was_energized and not off):
        return await _halt(host,port,"RD_OFF_not_currently_qualified",
                           observed_output_on=output_is_on)
    if qualified is None and was_energized:
        return await _halt(host,port,"required_native_observation_unavailable",
                           observed_output_on=output_is_on)

    # D18's existing paired owner drives load transitions and its ORIGINAL
    # offline reducer. No research-layer BW driver, background task or manual
    # fabrication of a stage-completed result. Production has no A1-A7
    # accepted owner, and such a START is rejected before admission.
    paired_terminal=None
    paired_tick=None
    if operation in ("bw_discharge","capacity"):
        if (operation=="capacity"
                and (cursor.pending_capacity_charge is None
                     or cursor.pending_capacity_rest is None)):
            # Sequence order is NOT proof of a physically completed model
            # charge or comparable REST. Deny before paired owner can ON.
            return await _halt(
                host,port,"CAPACITY_real_charge_REST_preparation_unproven",
                observed_output_on=output_is_on)
        owner=getattr(host,"_research_discharge_owner",None)
        if (owner is None or getattr(owner,"port",None) is not port
                or getattr(owner,"physical_acceptance_proven",False) is not True):
            return await _halt(host,port,"paired_owner_identity_missing",
                               observed_output_on=output_is_on)
        try:
            from runtime.discharge.offline_monitor import DischargeTick
            from application.research_discharge_handoff import (
                D18PairedTerminal,validate_original_paired_terminal,
            )
            stage_program=cursor.plan.steps[cursor.position].program
            capacity_context=({"capacity_cursor":cursor,"now_wall_s":wall}
                              if operation=="capacity" else {})
            result=await owner.advance(
                session_id=scope["session"],stage_id=scope["stage"],
                visit=visit,program=stage_program,
                preparation_charge=cursor.pending_capacity_charge,
                preparation_rest=cursor.pending_capacity_rest,
                now_monotonic=now,**capacity_context)
            if isinstance(result,DischargeTick):
                paired_tick=result
            elif isinstance(result,D18PairedTerminal):
                paired_terminal=validate_original_paired_terminal(
                    result,owner=owner,port=port,
                    session_id=scope["session"],stage_id=scope["stage"],
                    visit=visit,reviewed_program=stage_program)
                paired_tick=paired_terminal.tick
            elif result is not None:
                raise ValueError("untyped original D18 paired event")
            if paired_tick is not None:
                if operation=="capacity":
                    from application.research_capacity_preparation import capacity_attempt_matches
                    if not capacity_attempt_matches(cursor,paired_tick.attempt,now_s=wall):
                        raise ValueError("CAPACITY original pre-ON preparation binding missing")
                sample=bw_discharge_observation(
                    paired_tick,session_id=scope["session"],
                    stage_id=scope["stage"],visit=visit)
                if sample is None:
                    raise ValueError("D18 required qualified measurement missing")
                host._research_stage_samples.append(sample)
                samples=tuple(host._research_stage_samples)
        except Exception as exc:
            import logging
            logging.getLogger(__name__).exception("Original D18 paired owner failed")
            return await _halt(host,port,
                               "paired_D18_owner_uncertain:"+type(exc).__name__,
                               observed_output_on=output_is_on)
    # Manual SG uses the EXISTING battery-specific diagnostic store.
    # An observation recorded before THIS visit began is historical context,
    # never evidence that this program's manual stage was performed.
    manual_sample=None
    if operation=="manual":
        from battery_diagnostics_store import list_specific_gravity
        try:
            records=await list_specific_gravity(program["battery_id"],limit=1)
        except Exception:
            records=()
        if records:
            original=records[-1]
            if original.measured_at>=host._research_stage_started_wall_s:
                manual_sample=operator_sg_observation(
                    original,battery_id=program["battery_id"],
                    now_wall_s=wall,now_monotonic=now,
                    max_age_s=stage["limits"]["max_s"],
                    session_id=scope["session"],stage_id=scope["stage"],
                    visit=scope["visit"])
                if (manual_sample is not None and
                        not any(x.get("source_reference")==manual_sample["source_reference"]
                                for x in host._research_stage_samples)):
                    host._research_stage_samples.append(manual_sample)
                    samples=tuple(host._research_stage_samples)
    # Real active stage safety/analytic budget evaluated BEFORE the existing
    # recipe runner can generate another physical SET/ON.
    if operation=="step" and getattr(host,"_research_stage_binding",None) is None:
        # The CV/tail endpoint is necessarily UNKNOWN before first ON; this
        # must not suppress a separately admitted first SET. Hard active
        # measurement bounds still run before energization. Exact fresh R18
        # OFF is required; the ordinary recipe adapter also independently
        # checks its own owner port before enabling.
        from runtime.charge.analytics.research_stage_limits import (
            inspect_stage_measurement_limits,
        )
        pre=inspect_stage_measurement_limits(
            stage,samples,now_s=now,scope=scope)
        if pre.status!="WITHIN" or not off:
            return await _halt(host,port,"first_SET_native_preflight_failed",
                               observed_output_on=output_is_on)
        from runtime.charge.analytics.research_active_stage import ActiveStageDecision
        analysis=ActiveStageDecision("RUNNING","pre_first_SET",False)
    elif operation in ("bw_discharge","capacity") and paired_tick is None:
        # Physical switching/pre-load review takes ticks; no D18 sample can
        # exist before BW is ON. This is NOT a missing sensor permission to
        # energize: the paired owner checks its own independent interlocks.
        from runtime.charge.analytics.research_active_stage import ActiveStageDecision
        analysis=ActiveStageDecision("RUNNING","D18_owner_preload",False)
    else:
        analysis=inspect_active_stage(
            stage,program_max_s=program["limits"]["max_total_s"],
            samples=samples,now_s=now,stage_elapsed_s=elapsed,
            program_elapsed_s=total,stage_results=results,scope=scope)
    if analysis.status in ("LIMIT","DATA_INVALID"):
        return await _halt(host,port,analysis.reason,
                           observed_output_on=output_is_on)
    outcome=None
    function_decision=None
    receipt=getattr(host,"_research_last_off_receipt",None)
    completed=False
    if operation=="diagnostics":
        # The ONE START has already performed an up-to-date battery registry
        # review and independent physically OFF preflight. This is not a
        # second manual START or a fabricated capacity measurement.
        if getattr(host,"_research_diagnostics_accepted",False) is not True:
            return {"log_event":"RESEARCH_DIAGNOSTIC_PENDING"}
        if elapsed<stage.get("working_s",0):
            return {}
        completed=True
    elif operation in ("step","desulf"):
        binding=getattr(host,"_research_stage_binding",None)
        if operation in ("step","desulf"):
            # A D18 CAPACITY leaves XH charge contacts OPEN. Both ordinary
            # original Step and independently budgeted DESULF use the SAME
            # paired owner to close/read back the charge path BEFORE SET.
            # While active, original BW-OFF/XH-closed/RD state is rechecked;
            # DESULF's separate budget and reviewed physical envelope remain
            # independently mandatory, never substituted by the path check.
            from application.research_postload_step_owner import original_step_path_ready
            try:
                path=await original_step_path_ready(
                    host,port,binding=binding,output_is_on=output_is_on)
            except Exception:
                path="LOST"
            if path=="PENDING":
                return {"log_event":"RESEARCH_PAIRED_CHARGE_PATH_PENDING"}
            if path!="READY":
                return await _halt(host,port,"original_step_paired_charge_path_lost",
                                   observed_output_on=output_is_on)
        if binding is None:
            if operation=="desulf" or r01:
                # A Native R18=OFF source field alone does not permit the
                # first electrical SET if the controller's same-tick
                # physical state disagrees. Reuse the original stage limit
                # preflight already applied to Step; no D34 workaround.
                from runtime.charge.analytics.research_stage_limits import (
                    inspect_stage_measurement_limits,
                )
                safe=inspect_stage_measurement_limits(
                    stage,samples,now_s=now,scope=scope)
                if not off or safe.status!="WITHIN":
                    return await _halt(host,port,
                        "original_DESULF_native_OFF_or_stage_limits_unqualified",
                        observed_output_on=output_is_on)
            library=host._research_recipe_library
            from application.recipe_execution_adapter import RecipeExecutionIdentity
            identity=RecipeExecutionIdentity(
                host._v2_trace_session_id,host._research_trace_id)
            root=Path(library.root)/"_runs"/host._v2_trace_session_id.replace(":","_")/(
                stage["id"]+"_"+str(visit))
            source_recipe=(stage["recipe"] if operation=="step" else
                           stage["method_profile"]["document"])
            try:
                binding=prepare_existing_recipe_binding(
                    catalog=type("_Source",(),{"library":library})(),
                    recipe_id=source_recipe["name"],
                    version=source_recipe["version"],port=port,
                    identity=identity,safety_context=host._research_safety_context,
                    voltage_ceiling_v=host._research_voltage_ceiling_v,
                    state_path=root/"runner.json",journal_path=root/"events.jsonl")
                if operation=="desulf" or r01:
                    from application.research_desulf_existing_owner import (
                        initialize_original_desulf_budget,
                    )
                    binding=await initialize_original_desulf_budget(
                        host=host,port=port,stage=stage,visit=visit,
                        binding=binding,qualified=qualified)
            except Exception as exc:
                import logging
                logging.getLogger(__name__).exception("Original Step/DESULF binding failed")
                return await _halt(host,port,
                    "original_DESULF_budget_before_SET_failed:"+type(exc).__name__,
                    observed_output_on=output_is_on)
            host._research_stage_binding=binding
            if operation=="desulf" or r01:
                # Once per original session: do not SET before the existing
                # ESP edge deadline has positively armed with fresh Native
                # post-action proof. Uncertain ARM never gets retried.
                from application.research_desulf_edge_deadline import (
                    arm_original_desulf_deadline,
                )
                try:
                    await arm_original_desulf_deadline(
                        host,binding=binding,port=port)
                except Exception as exc:
                    return await _halt(host,port,
                        "DESULF_edge_deadline_ARM_unqualified:"+type(exc).__name__,
                        observed_output_on=output_is_on)
        if r01 and analysis.status=="GOAL_REACHED":
            # Advisory R01 CV endpoint has qualified owner samples, but
            # original Step must itself reach terminal OFF and retire the
            # reviewed physical budget before D18 may advance.
            host._research_r01_goal_met=True
        if operation=="step" and not r01 and analysis.status in (
                "GOAL_REACHED","PLANNED_DOSE","NO_EFFECT"):
            if not isinstance(receipt,ActionReceipt) or not receipt.output_off:
                try:
                    receipt=await _off_via_existing_port(
                        host,port,stage,visit,reason=analysis.status)
                except BaseException:
                    return await _halt(host,port,"active_endpoint_OFF_uncertain",
                                       observed_output_on=output_is_on)
            outcome=analysis.status
            completed=True
        else:
            if binding.session.state.completed:
                if (not isinstance(receipt,ActionReceipt)
                        or receipt.accepted is not True
                        or receipt.verified is not True
                        or receipt.output_off is not True
                        or not isinstance(receipt.native_off_witness_reference,str)
                        or not receipt.native_off_witness_reference.startswith(
                            "execution-port-off:") or not off):
                    return await _halt(host,port,"recipe_terminal_OFF_missing",
                                       observed_output_on=output_is_on)
                if operation=="desulf" or r01:
                    # Original SQLite budget owner must have retired the
                    # exact full SET/OFF phase inventory. No D34 dose or
                    # advisory expiry is a treatment completion witness.
                    from application.research_desulf_existing_owner import (
                        original_desulf_terminal_review,
                    )
                    try:
                        desulf_result=await original_desulf_terminal_review(
                            host=host,stage=stage,binding=binding,
                            receipt=receipt,current_rd_off=off)
                    except Exception:
                        desulf_result=None
                    if desulf_result is None:
                        return await _halt(host,port,
                            "DESULF_original_budget_retirement_or_OFF_unqualified",
                            observed_output_on=output_is_on)
                    # Clear once AFTER original SQLite RETIRE and fresh
                    # physical terminal R18 OFF, never on a software timer.
                    from application.research_desulf_edge_deadline import (
                        clear_original_desulf_deadline,
                    )
                    try:
                        cleared=await clear_original_desulf_deadline(
                            host,binding=binding,port=port,
                            physical_terminal_completed=True)
                    except Exception:
                        cleared=False
                    if not cleared:
                        return await _halt(host,port,
                            "DESULF_edge_deadline_CLEAR_unqualified",
                            observed_output_on=output_is_on)
                    # Original edge watchdog belongs to this completed
                    # physical Step visit. The next independently admitted
                    # R01/R02 method inside the SAME D18 session requires a
                    # fresh ARM; retaining a cleared prior guard would
                    # wrongly block the next method or tempt a stale reuse.
                    host._research_desulf_edge_deadline=None
                    host._research_desulf_edge_off_upper_s=None
                    host._research_desulf_edge_bound_reference=None
                    if r01:
                        host._research_r01_completed=desulf_result
                        outcome=("GOAL_REACHED" if getattr(
                            host,"_research_r01_goal_met",False)
                            else "COMPLETED")
                    else:
                        host._research_desulf_completed=desulf_result
                        outcome="COMPLETED"
                completed=True
            else:
                values={"voltage":voltage,"current":current}
                if temp_ext is not None:
                    values["temperature"]=temp_ext
                if operation=="desulf" or r01:
                    from application.research_desulf_edge_deadline import (
                        inspect_original_desulf_deadline,
                    )
                    try:
                        await inspect_original_desulf_deadline(host,port=port)
                    except Exception as exc:
                        return await _halt(host,port,
                            "DESULF_edge_deadline_lost:"+type(exc).__name__,
                            observed_output_on=output_is_on)
                try:
                    updated,command_receipt=await advance_in_existing_session(
                        binding.session,host=SimpleNamespace(_cap_current=host._research_cap_current),port=port,
                        now_s=wall,measurements=values,
                        safety_context=binding.safety_context,
                        voltage_ceiling_v=binding.voltage_ceiling_v,
                        state_path=binding.state_path,
                        journal_path=binding.journal_path,
                        reviewed_budget=binding.reviewed_budget,
                        strict_off_proof=True)
                except Exception as exc:
                    import logging
                    logging.getLogger(__name__).exception("Original Step owner failed")
                    return await _halt(
                        host,port,"original_recipe_execution_uncertain:"+type(exc).__name__,
                        observed_output_on=output_is_on)
                binding.session=updated
                if command_receipt is not None:
                    if not command_receipt.verified:
                        return await _halt(host,port,"recipe_pending_action_unverified",
                                           observed_output_on=output_is_on)
                    if command_receipt.output_off:
                        if not command_receipt.native_off_witness_reference:
                            return await _halt(host,port,"recipe_native_OFF_unverified",
                                               observed_output_on=output_is_on)
                        host._research_last_off_receipt=command_receipt
                return {}
    elif operation=="native":
        from application.research_native_existing_owner import (
            begin_original_native_stage, original_native_terminal_off,
        )
        binding=getattr(host,"_research_native_stage_binding",None)
        if binding is None:
            if not off:
                return await _halt(host,port,"Native_first_SET_requires_fresh_OFF",
                                   observed_output_on=output_is_on)
            try:
                from application.research_native_reentry import prepare_original_charge_path
                if not await prepare_original_charge_path(host,port):
                    return {"log_event":"RESEARCH_PAIRED_CHARGE_PATH_PENDING"}
                await begin_original_native_stage(
                    host,stage=stage,program=program,port=port,
                    native_live=native_live,voltage=voltage,current=current,
                    temp_ext=temp_ext,ah=ah,now_s=wall)
            except Exception as exc:
                import logging
                logging.getLogger(__name__).exception("Original Native first enable uncertain")
                return await _halt(
                    host,port,"original_Native_enable_unconfirmed:"+type(exc).__name__,
                    observed_output_on=output_is_on)
            return {}
        if (binding.session_id!=host._v2_trace_session_id
                or binding.stage_id!=stage["id"] or binding.visit!=visit):
            return await _halt(host,port,"original_Native_stage_binding_changed",
                               observed_output_on=output_is_on)
        from application.research_native_reentry import original_charge_path_still_ready
        try:
            path_ready=await original_charge_path_still_ready(
                host,port,output_is_on=output_is_on)
        except Exception:
            path_ready=False
        if not path_ready:
            return await _halt(host,port,"original_paired_charge_path_lost",
                               observed_output_on=output_is_on)
        from application.research_mix_existing_owner import (
            reviewed_mix_pair,original_mix_terminal_off,
        )
        mix_pair=reviewed_mix_pair(program)
        if (mix_pair is not None
                and stage["id"]==mix_pair[0]["id"]
                and host.current_stage==host.STAGE_SAFE_WAIT):
            # The ORIGINAL MIX authority has requested and independently
            # completed physical OFF. Its ordinary FINAL SAFE_WAIT may later
            # switch storage ON; research instead owns passive REST. Accept
            # only the original port's committed MIX witness + fresh R18=OFF.
            from runtime.charge.persistence import SESSION_FILE
            terminal=original_mix_terminal_off(
                host,path=SESSION_FILE,native_off=off,now_s=wall)
            if terminal is None:
                return await _halt(host,port,
                    "original_MIX_physical_OFF_checkpoint_unconfirmed",
                    observed_output_on=output_is_on)
            host._research_native_terminal_off=terminal
            outcome="COMPLETED"
            completed=True
        elif (mix_pair is not None
              and stage["id"]==mix_pair[0]["id"]
              and host.current_stage==host.STAGE_DONE):
            # A recovery branch completed without a reviewed MIX. It cannot
            # stand in for the selected experimental method.
            return await _halt(host,port,
                "original_recovery_finished_without_reviewed_MIX",
                observed_output_on=output_is_on)
        elif host.current_stage==host.STAGE_DONE:
            # No D18 success from mere Done or an OFF-request ACK.
            # The ORIGINAL Normal charge dispatcher must have committed
            # its separate Native R18 OFF observation through its CAS.
            try:
                from runtime.charge.persistence import SESSION_FILE
                terminal=original_native_terminal_off(
                    host,path=SESSION_FILE,native_off=off,now_s=wall)
            except (OSError,ValueError,TypeError):
                terminal=None
            if terminal is None:
                return {"log_event":"RESEARCH_NATIVE_TERMINAL_OFF_REVIEW_PENDING"}
            if getattr(host,"_research_model_finish_plan",None) is not None:
                from application.research_finish_existing_owner import (
                    ResearchFinishResult,
                )
                if not isinstance(getattr(host,"_research_finish_completion",None),
                                  ResearchFinishResult):
                    return await _halt(host,port,
                        "original_model_FINISH_terminal_or_watchdog_unconfirmed",
                        observed_output_on=output_is_on)
                if (host._research_finish_completion.terminal_off_witness
                        !=terminal["off_witness"]):
                    return await _halt(host,port,
                        "original_model_FINISH_terminal_session_changed",
                        observed_output_on=output_is_on)
            host._research_native_terminal_off=terminal
            from application.research_native_reentry import retain_original_main_guard_after_terminal
            try:
                retain_original_main_guard_after_terminal(host,now_monotonic=now)
            except ValueError as exc:
                return await _halt(host,port,str(exc),observed_output_on=output_is_on)
            if getattr(host,"_research_capacity_binding",None) is not None:
                from application.research_capacity_preparation import qualify_original_model_charge
                try:
                    charge=await qualify_original_model_charge(host,terminal)
                except Exception:
                    charge=None
                if charge is None:
                    return await _halt(host,port,"CAPACITY_model_charge_unqualified",
                                       observed_output_on=output_is_on)
                host._research_capacity_full_charge=charge
                host._research_capacity_finish_binding=None
            outcome="COMPLETED"
            completed=True
        else:
            # Same original model stage runtime including Cooling, MAIN,
            # preexisting Native recipe parameters, and all its protections.
            # The flag bypasses only D34's outer router for THIS nested call.
            # The cursor remains attached so all canonical writes retain it.
            from application.charge_session_tick import run_charge_session_tick
            if getattr(host,"_research_native_delegating",False):
                return await _halt(host,port,"recursive_native_stage_owner",
                                   observed_output_on=output_is_on)
            from application.research_mix_existing_owner import (
                original_mix_observed_live,
            )
            original_mix_observed_live(
                host,native_stage=stage,visit=visit,qualified=qualified,
                output_is_on=output_is_on,native_live=native_live)
            host._research_native_delegating=True
            try:
                actions=await run_charge_session_tick(
                    host,voltage,current,temp_ext,is_cv,ah,output_is_on,
                    manual_off_active=manual_off_active,is_cc=is_cc,
                    manual_active=manual_active,native_live=native_live,
                    main_sample_transition=main_sample_transition)
            except Exception as exc:
                import logging
                logging.getLogger(__name__).exception("Original Native method tick uncertain")
                return await _halt(host,port,
                                   "original_Native_method_tick_failed:"+type(exc).__name__,
                                   observed_output_on=output_is_on)
            finally:
                host._research_native_delegating=False
            if actions.get("emergency_stop"):
                return await _halt(host,port,
                                   "original_Native_method_safety_stop",
                                   observed_output_on=output_is_on)
            # If the existing original DESULF Step already consumed its
            # independently budgeted exposure, the subsequent whole Native
            # RECOVERY/MIX owner must NOT silently enter a second DESULF
            # outside that reviewed method. Stop BEFORE the returned action
            # batch can issue the extra physical SET.
            from application.research_combined_recovery import (
                reviewed_desulf_mix_program,
            )
            combined=reviewed_desulf_mix_program(program)
            if (combined is not None and stage["id"]==combined[1]["id"]
                    and host.current_stage==host.STAGE_DESULFATION):
                return await _halt(host,port,
                    "combined_recovery_duplicate_unreviewed_native_DESULF",
                    observed_output_on=output_is_on)
            if (actions.get("turn_off")
                    and not actions.get("normal_completion_off_proof_required")
                    and not actions.get("model_main_finish_off_proof_required")):
                # Original cooling/recovery SAFE_WAIT may deliberately
                # turn OFF, but D34 only admits NORMAL full Native charge.
                if host.current_stage not in (
                        host.STAGE_COOLING,host.STAGE_SAFE_WAIT):
                    return await _halt(host,port,
                        "original_Native_unreviewed_OFF",
                        observed_output_on=output_is_on)
            for key,field in (("set_voltage","voltage_v"),
                              ("set_current","current_a")):
                maximum=stage["limits"].get(field)
                value=actions.get(key)
                if (maximum is not None and value is not None
                        and (type(value) not in (int,float)
                             or value>maximum)):
                    return await _halt(host,port,
                        "original_Native_workpoint_exceeds_stage_ceiling",
                        observed_output_on=output_is_on)
            return actions
    elif operation=="mix":
        # The original recovery MAIN/MIX owner already performed the stage.
        # This D18 event ONLY consumes its observed energized Native cohort
        # and the original ExecutionPort's post-MIX SAFE_WAIT OFF receipt.
        from application.research_mix_existing_owner import verified_prior_mix
        result=verified_prior_mix(
            host,program=program,stage=stage,
            terminal=getattr(host,"_research_native_terminal_off",None))
        if result is None or not off:
            return await _halt(host,port,
                "original_MIX_live_stage_or_physical_OFF_unqualified",
                observed_output_on=output_is_on)
        outcome="COMPLETED"
        completed=True
    elif operation=="finish":
        # FINISH was already executed by the original D08 MAIN continuation.
        # This D18 visit independently accepts its completed exact-model
        # physical receipts and edge-watchdog clearance, never another SET.
        from application.research_finish_existing_owner import (
            verified_prior_finish,
        )
        result=verified_prior_finish(
            host,program=program,stage=stage,
            terminal=getattr(host,"_research_native_terminal_off",None))
        if result is None or not off:
            return await _halt(host,port,
                "original_FINISH_model_completion_not_qualified",
                observed_output_on=output_is_on)
        outcome="COMPLETED"
        completed=True
    elif operation=="rest":
        if stage.get("completion") is not None:
            if analysis.status in ("GOAL_REACHED","PLANNED_DOSE","NO_EFFECT"):
                if elapsed>=stage.get("working_s",0):
                    outcome=analysis.status
                    completed=True
        else:
            binding=getattr(host,"_research_capacity_binding",None)
            leg=binding.for_rest(stage["id"]) if binding is not None else None
            duration=(leg.rest_method.minimum_rest_s if leg is not None
                      else stage["limits"]["max_s"])
            if elapsed>=stage.get("working_s",duration):
                completed=True
    elif operation=="analysis":
        if elapsed>=stage.get("working_s",0):
            # A typed post-NORMAL function gate is a read of the ORIGINAL
            # independent diagnostic registry, AFTER a physically completed
            # model NORMAL/FINISH. It does not interpret U/I/SG as function.
            profile=stage.get("method_profile")
            if isinstance(profile,dict) and profile.get("kind")=="function":
                try:
                    if "treatment_stage_id" in profile["document"]:
                        # Same D18 cursor and D11 reviewed comparison; physical
                        # treatment/REST receipts are checked BEFORE decision.
                        from application.research_post_treatment_function import (
                            assess_original_post_treatment_function,
                        )
                        function_decision=await assess_original_post_treatment_function(
                            program=program,cursor=cursor,analysis_stage=stage,
                            session_id=host._v2_trace_session_id,now_wall_s=wall)
                    else:
                        from application.research_post_normal_function import (
                            assess_original_post_normal_function,
                        )
                        function_decision=await assess_original_post_normal_function(
                            program=program,history=cursor.research_stage_history,
                            analysis_stage=stage,
                            session_id=host._v2_trace_session_id,now_wall_s=wall)
                except (ValueError,TypeError,KeyError,AttributeError):
                    return await _halt(host,port,
                        "original_D11_function_source_unqualified",
                        observed_output_on=output_is_on)
                if function_decision.outcome in ("SAFETY_STOP","METHOD_STOP"):
                    return await _halt(
                        host,port,function_decision.reason,
                        observed_output_on=output_is_on)
                outcome=function_decision.outcome
            completed=True
    elif operation=="disposition":
        if elapsed>=stage.get("working_s",0):
            completed=True
    elif operation=="manual":
        # D18's existing MANUAL_MEASUREMENT review checks the stage-specific
        # cell and original manually-recorded qualified evidence again.
        if manual_sample is None:
            return {"log_event":"RESEARCH_MANUAL_MEASUREMENT_PENDING"}
        if stage.get("completion") is not None:
            if analysis.status not in (
                    "GOAL_REACHED","PLANNED_DOSE","NO_EFFECT"):
                return {"log_event":"RESEARCH_MANUAL_ANALYSIS_PENDING"}
            outcome=analysis.status
        completed=True
    elif operation in ("bw_discharge","capacity"):
        if paired_terminal is None:
            return {}
        completed=True
        outcome="COMPLETED"
    else:
        return await _halt(host,port,"unsupported_research_stage_owner",
                           observed_output_on=output_is_on)
    capacity_binding=getattr(host,"_research_capacity_binding",None)
    full_charge=None
    rest_review=None
    capacity_comparison=None
    service_disposition=None
    if completed and operation=="disposition":
        from application.research_service_disposition import disposition_from_original_history
        from application.research_service_functional_outcome import (
            independent_d11_function,
        )
        from battery_registry import latest_service_review
        try:
            current_review=await latest_service_review(program["battery_id"])
        except Exception:
            # Optional independent FUNCTION review cannot become a new
            # availability gate on the already physically completed method.
            current_review=None
        try:
            evidence=independent_d11_function(program,cursor,current_review)
            service_disposition=disposition_from_original_history(
                program=program,cursor=cursor,off_proven=off,
                independent_function=evidence)
        except (ValueError,TypeError,KeyError):
            return await _halt(host,port,"original_D11_service_disposition_unqualified",
                               observed_output_on=output_is_on)
    if (completed and operation=="capacity" and capacity_binding is not None
            and paired_terminal is not None):
        from application.research_capacity_comparison import compare_original_capacity_visits
        try:
            capacity_comparison=await compare_original_capacity_visits(
                capacity_binding,cursor,paired_terminal)
        except Exception:
            # Missing/failed scientific comparison must not reclassify the
            # original safe D18 discharge as a successful restoration.
            capacity_comparison=None
    if completed and capacity_binding is not None:
        if (capacity_binding.for_charge(stage["id"]) is not None
                or operation=="native" and getattr(host,"_research_model_finish_plan",None) is None):
            full_charge=getattr(host,"_research_capacity_full_charge",None)
        elif capacity_binding.for_rest(stage["id"]) is not None:
            from application.research_capacity_preparation import qualify_original_capacity_rest
            try:
                rest_review=await qualify_original_capacity_rest(
                    host,cursor.pending_capacity_charge,now_s=wall)
            except Exception:
                rest_review=None
            # Scientific working duration may precede the last recorded D063
            # sample. Continue passive REST within the already published bound.
            if rest_review is None:
                completed=False
    if not completed:
        if operation=="rest":
            # Use the same canonical writer as the ordinary charge tick:
            # long qualified passive REST must not disappear from D063
            # merely because no D18 transition has occurred yet.
            try:
                host._save_session(voltage,current,ah)
            except Exception:
                return await _halt(host,port,"research_rest_checkpoint_failed",
                                   observed_output_on=output_is_on)
        return {}
    flags={
        "step_reference":stage["id"],
        "independent_rd_off":(
            (off and isinstance(receipt,ActionReceipt)
             and receipt.accepted and receipt.verified and receipt.output_off)
            if operation=="desulf" else
            True if operation=="step"
            and isinstance(receipt,ActionReceipt)
            and receipt.output_off else off),
        "independent_review_accepted":True,
        "diagnostics_accepted":operation=="diagnostics",
        "diagnostic_decision_reference":(
            str(host._research_initial_review_id)
            if operation=="diagnostics" and host._research_initial_review_id
            else "existing_start:qualified_registry_and_telemetry"
            if operation=="diagnostics" else None),
        "charge_method_completed":(
            (operation=="step" and outcome is None)
            or (operation=="native" and completed
                and getattr(host,"_research_native_terminal_off",None) is not None)
            or (operation=="finish" and completed
                and getattr(host,"_research_finish_completion",None) is not None)),
        "research_native_off_reference":(
            host._research_native_terminal_off["off_witness"]
            if operation in ("native","finish") and
            getattr(host,"_research_native_terminal_off",None) is not None
            else None),
        "research_outcome":outcome,
        "treatment_completed":operation in ("mix","desulf") and completed,
        "treatment_completion_reference":(
            host._research_mix_completed.independent_mix_off_witness
            if operation=="mix" and completed else
            host._research_desulf_completed["budget_retirement_reference"]
            if operation=="desulf" and completed else None),
        "research_off_receipt":receipt if operation in ("step","desulf") else None,
        "research_samples":samples,
        "research_stage_results":results,
        "research_now_s":now,
        "research_stage_elapsed_s":elapsed,
        "research_program_elapsed_s":total,
        "full_charge_preparation":full_charge,
        "postcharge_rest_review":rest_review,
        "rest_comparable":operation=="rest",
        "service_retired":operation=="disposition",
        "discharge_result":(
            paired_terminal.finalized_result()
            if paired_terminal is not None else None),
        "discharge_decision":(
            paired_terminal.tick.decision if paired_terminal is not None else None),
        "discharge_tick":(
            paired_terminal.tick if paired_terminal is not None else None),
        "independent_bw_off":(
            paired_terminal is not None if operation in ("bw_discharge","capacity")
            else True),
        "physical_load_off":(
            paired_terminal is not None if operation in ("bw_discharge","capacity")
            else True),
        "exposure_bounded_until_off":(
            paired_terminal is not None if operation in ("bw_discharge","capacity")
            else True),
        "research_visit_observation":{
            "last_qualified_measurement":(
                manual_sample if manual_sample is not None else
                qualified if qualified is not None else None),
            # Preserve the ORIGINAL tick's wall timestamp at the completed
            # REST boundary. Native source timestamps are monotonic and must
            # never be compared directly to independently reviewed wall
            # timestamps of functional measurement.
            "rest_completed_at_wall_s":(
                wall if operation=="rest" and completed else None),
            # For a manual SG source, the original D18 event primarily
            # records operator evidence. Also preserve its independently
            # qualified same-visit Native R18 OFF, already observed by this
            # same D18 tick, so a later original recharge never treats a
            # hydrometer value as proof that the RD output is physically OFF.
            "native_off_confirmation":(
                qualified if operation=="manual" and off
                and manual_sample is not None else None),
            "charge_exposure":(
                host._research_stage_exposure_summary
                if operation in ("step","desulf") else None),
            "capacity_comparison":capacity_comparison,
            "service_disposition":service_disposition,
            "post_normal_function":(
                function_decision.to_document()
                if function_decision is not None else None),
            # Last *actual* qualified Kelvin BW measurement is only a
            # scientific source when the original paired owner completed
            # its finite test and proved physical RD/BW/XH OFF. It never
            # becomes a separate D34 sensor or actuator.
            "bw_terminal_measurement":(
                bw_discharge_observation(
                    paired_tick,session_id=scope["session"],
                    stage_id=stage["id"],visit=visit)
                if paired_terminal is not None else None),
            "discharge":(
                {**paired_tick.metadata(),
                 "finalized_result":paired_terminal.finalized_result().value,
                 "off_proven":True,
                 "rd_off_reference":paired_terminal.rd_off_reference,
                 "bw_off_reference":paired_terminal.bw_off_reference,
                 "physical_load_off_reference":paired_terminal.physical_load_off_reference,
                 "through_off_exposure_reference":paired_terminal.through_off_exposure_reference}
                if paired_terminal is not None else None),
            "native_initial":(
                host._research_native_stage_binding.initial_observation.to_document()
                if operation=="native" and
                getattr(getattr(host,"_research_native_stage_binding",None),
                        "initial_observation",None) is not None
                else None),
            "native_model_terminal":(
                dict(host._research_native_terminal_off)
                if operation in ("native","finish") and
                getattr(host,"_research_native_terminal_off",None) is not None
                else None),
            "model_finish":(
                host._research_finish_completion.to_document()
                if operation in ("native","finish") and
                getattr(host,"_research_finish_completion",None) is not None
                else None),
            "model_mix":(
                host._research_mix_completed.to_document()
                if operation in ("native","mix") and
                getattr(host,"_research_mix_completed",None) is not None
                else None),
            "model_desulf":(
                dict(host._research_desulf_completed)
                if operation=="desulf" and
                getattr(host,"_research_desulf_completed",None) is not None
                else None),
            "model_r01":(
                dict(host._research_r01_completed)
                if r01 and getattr(host,"_research_r01_completed",None)
                   is not None else None),
        },
    }
    if full_charge is not None or rest_review is not None:
        from dataclasses import asdict
        if full_charge is not None:
            flags["research_visit_observation"]["full_charge_preparation"]=asdict(full_charge)
        if rest_review is not None:
            flags["research_visit_observation"]["postcharge_rest_review"]=asdict(rest_review)
    decision=complete_reviewed_step(cursor,**flags)
    if decision.status is SequenceStatus.AWAIT_CONDITION:
        if operation=="rest":
            try:
                host._save_session(voltage,current,ah)
            except Exception:
                return await _halt(host,port,"research_rest_checkpoint_failed",
                                   observed_output_on=output_is_on)
        return {"log_event":"RESEARCH_WAIT_CONDITION"}
    if decision.status not in (
            SequenceStatus.NEXT_STEP_REVIEW,SequenceStatus.FINISHED):
        return await _halt(host,port,decision.reason,
                           observed_output_on=output_is_on)
    host._research_sequence_cursor=decision.cursor
    if (operation=="finish"
            and getattr(host,"_research_method_reviews",None) is not None
            and any(s["id"]==decision.next_reference
                    and s["operation"]=="desulf" for s in program["stages"])):
        finish=getattr(host,"_research_finish_completion",None)
        if (finish is None or finish.watchdog_clear_confirmed is not True
                or getattr(host,"_existing_recipe_execution_binding",None)
                   is not None
                or getattr(host,"_model_finish_watchdog_armed",None) is not False
                or getattr(host,"_step_recipe_session_identity",None) is None):
            return await _halt(host,port,
                "original_manufacturer_finish_not_retired_before_DESULF",
                observed_output_on=output_is_on)
        host._step_recipe_session_identity=None
        host._model_finish_bound_plan=None
    if (operation=="finish"
            and getattr(host,"_research_method_reviews",None) is not None):
        # A manufacturer FINISH before a finite diagnostic LOAD_TEST is
        # already physically complete when D18 chooses the published REST.
        # Retire its original Step identity at this exact D18 transition;
        # the ORIGINAL canonical Step CAS checks its watchdog/OFF source.
        from runtime.charge.programs.research_postload_function_recharge import (
            postload_function_recharge_stages,
        )
        load_return=next((
            plan for candidate in program["stages"]
            if candidate["operation"]=="native"
            for plan in [postload_function_recharge_stages(
                program,candidate["id"])]
            if plan is not None
            and plan.initial_finish is not None
            and plan.initial_finish["id"]==stage["id"]
            and plan.rest["id"]==decision.next_reference
        ),None)
        if load_return is not None:
            finish=getattr(host,"_research_finish_completion",None)
            if (finish is None or finish.watchdog_clear_confirmed is not True
                    or getattr(host,"_existing_recipe_execution_binding",None)
                       is not None
                    or getattr(host,"_model_finish_watchdog_armed",None) is not False
                    or getattr(host,"_step_recipe_session_identity",None) is None):
                return await _halt(host,port,
                    "original_manufacturer_finish_not_retired_before_LOAD_TEST",
                    observed_output_on=output_is_on)
            host._step_recipe_session_identity=None
            host._model_finish_bound_plan=None
    if (operation=="mix"
            and getattr(host,"_research_method_reviews",None) is not None
            and getattr(host,"_research_program_outer_intent",None) is not None):
        # The ORIGINAL Native MIX SAFE_WAIT independent physical OFF and D18
        # reviewed MIX stage have BOTH completed. Retire only that method's
        # RECOVERY permission; retain the immutable global D18 session.
        from pb_domain import ChargeIntent
        previous=getattr(host,"_service_review_binding",None)
        mix=getattr(host,"_research_mix_completed",None)
        if (previous is None or mix is None
                or previous.intent not in ("recovery","conditioning")
                or mix.session_id!=host._v2_trace_session_id
                or mix.mix_stage_id!=stage["id"]
                or not isinstance(mix.independent_mix_off_witness,str)
                or not mix.independent_mix_off_witness.startswith(
                    "execution-port-off:")):
            return await _halt(host,port,
                "original_MIX_method_not_physically_retired",
                observed_output_on=output_is_on)
        host._service_review_binding=None
        host._v2_intent=host._research_program_outer_intent
        host._research_voltage_ceiling_v=host._research_base_voltage_ceiling_v
        host._initialize_shadow_session(started_at=wall)
        host._research_program_outer_intent=None
    if (operation=="desulf" or r01) and getattr(
            host,"_research_method_reviews",None) is not None:
        # Original D18 actually completed the retired budgeted method and
        # exact physical terminal OFF. Do not retain its RECOVERY authority
        # on following REST, ANALYSIS or another NORMAL stage.
        host._service_review_binding=None
        host._research_voltage_ceiling_v=host._research_base_voltage_ceiling_v
    if operation=="native":
        # The original Normal owner is now DONE and independent OFF is
        # recorded. Return to the non-energizing research substrate; it
        # is *never* allowed to enter ordinary profile ticks here.
        host._native_recipe_session_selection=None
        host._research_native_stage_binding=None
        host.current_stage=host.STAGE_PREP
    host._research_stage_binding=None
    host._research_stage_key=None
    # Atomically persist D18 progress in the existing charge_session writer.
    try:
        host._save_session(voltage,current,ah)
    except BaseException:
        return await _halt(host,port,"research_transition_checkpoint_failed",
                           observed_output_on=output_is_on)
    if decision.status is SequenceStatus.FINISHED:
        host.stop(clear_session=False)
        return {"log_event":"RESEARCH_PROGRAM_FINISHED",
                "notify":"Составная программа завершена; результат доступен через D34."}
    return {"log_event":"RESEARCH_STAGE_ADVANCED "+stage["id"]+
            " -> "+str(decision.next_reference)}
