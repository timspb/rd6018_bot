"""Non-energizing composite START inside the existing serialized START owner.

Reuse existing START_PENDING CAS, detached canonical projection, original
charge session and current owner lock. No second hardware admission mechanism,
scheduler or auto-resume. First physical enable is owned by a later original
charge-session tick, only when a reviewed electrical stage is reached.
"""
from __future__ import annotations

import asyncio
import tempfile
import time
import uuid
from pathlib import Path
from dataclasses import dataclass
from pb_domain import ChargeIntent
from typing import Any

from application.start_transaction_adapter import (
    StartTransactionOutcome,StartPersistenceStatus,
)
from runtime.charge.persistence import (
    StartPendingAction,StartPendingStatus,
    begin_start_pending,finish_start_pending,read_start_pending,
    project_session_document,
)
from runtime.charge.session import new_trace_identity
from runtime.discharge.sequence import SequenceCursor
from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from application.research_program_sequence import bind_research_sequence
from application.start_transaction_validation import canonical_candidate_readback_matches


@dataclass(frozen=True)
class ResearchStartPreparation:
    program: dict
    plan: Any


def prepare_research_start(app,pending):
    if (getattr(pending,"recipe_id",None) is not None
            or getattr(pending,"native_recipe_name",None) is not None):
        raise ValueError("composite, Step and Native START selections are mutually exclusive")
    catalog=app._user_recipe_catalog
    program=ResearchProgramLibrary(
        catalog.library,
        NativeRecipeDraftLibrary(catalog.library.root.parent/"native_recipe_drafts"),
    ).load(pending.research_program_id,pending.research_program_version)
    if program["battery_id"]!=pending.battery_id:
        raise ValueError("research program bound to another registered battery")
    # Each manufacturer FINISH must extend its own original Native NORMAL;
    # repeated charges reuse the D08 physical owner with separate durable
    # per-visit FINISH journals and physical readback, not a second executor.
    from application.research_finish_existing_owner import reviewed_finish_pair,reviewed_finish_pairs
    from application.research_mix_existing_owner import reviewed_mix_pair
    from application.research_native_reentry import normal_recharge_stage
    recharge_stage=normal_recharge_stage(program)
    from runtime.charge.programs.research_postload_step import postload_step_ids
    postload_steps=set()
    for charge in recharge_stage or ():
        bridge=postload_step_ids(program,charge["id"]) or ()
        postload_steps.update(
            stage_id for stage_id in bridge if any(
                s["id"]==stage_id and s["operation"]=="step"
                for s in program["stages"]))
    finish_pairs=reviewed_finish_pairs(program)
    finish_pair=finish_pairs[0] if finish_pairs else None
    mix_pair=reviewed_mix_pair(program)
    from application.research_desulf_existing_owner import reviewed_desulf_stage
    desulf_stage=reviewed_desulf_stage(program)
    from application.research_combined_recovery import reviewed_desulf_mix_program
    combined=reviewed_desulf_mix_program(program)
    # With independently reviewed stage-local methods, the original D18
    # visits can share ONE outer session without sharing method intent.
    # Each original physical owner and manufacturer FINISH remains exclusive
    # during its active visit; the topology no longer bans their coexistence.
    # Existing D08 NORMAL FINISH and existing Native RECOVERY MIX have
    # different local original owners. Their presence within a reviewed
    # D18 graph is not a shared simultaneous physical authorization.
    if (finish_pair is not None and mix_pair is not None
            and any(pair[0]["id"]==mix_pair[0]["id"]
                    for pair in finish_pairs)):
        raise ValueError("same original Native cannot own NORMAL FINISH and MIX")
    # Positive producer is deliberately narrower than schema. Unsupported
    # actual hardware methods are never converted into inactive 'success'.
    for stage in program["stages"]:
        if stage["operation"] not in (
                "diagnostics","step","native","finish","mix","desulf","rest",
                "analysis","manual","disposition","bw_discharge","capacity"):
            raise ValueError(
                "composite method has no original runtime stage binding: "
                +stage["operation"])
        if stage["operation"]=="finish":
            if not any(stage is pair[1] for pair in finish_pairs):
                raise ValueError("unbound original manufacturer FINISH")
        if stage["operation"]=="mix":
            if (mix_pair is None or stage is not mix_pair[1]):
                raise ValueError("unbound original Native MIX")
        if stage["operation"]=="desulf":
            if desulf_stage is None or stage is not desulf_stage:
                raise ValueError("unbound original Step DESULF")
        if stage["operation"]=="native":
            from application.research_native_existing_owner import (
                resolve_original_native_stage,
            )
            stage_intent=pending.intent
            if mix_pair is not None and stage["id"]==mix_pair[0]["id"]:
                from runtime.charge.programs.native_recipe_catalog import (
                    get_native_recipe,
                )
                stage_intent=ChargeIntent(get_native_recipe(
                    program["bindings"][stage["id"]]["document"][
                        "base_recipe_id"]).intent)
            resolve_original_native_stage(
                stage,program,
                library=NativeRecipeDraftLibrary(
                    catalog.library.root.parent/"native_recipe_drafts"),
                profile=pending.profile,intent=stage_intent)
            # Original Native owns PREP/MAIN/physical terminal; manufacturer
            # FINISH is handed off only to the same original D08 model owner.
            # Unsupported neighboring energized stages never become virtual
            # completion, regardless of research programme topology.
            if (stage["max_visits"]!=1 or stage.get("completion") is not None
                    or (recharge_stage is None
                        and (mix_pair is None or mix_pair[0] is not stage)
                        and any(s["operation"] in (
                        "step","native","main","desulf")
                        for s in program["stages"]
                        if s is not stage
                        and s is not desulf_stage
                        and not (mix_pair is not None
                                 and mix_pair[0] is s))
                        and not (combined is not None and combined[1] is stage))
                    or (mix_pair is not None
                        and mix_pair[0] is not stage
                        and stage_intent is not ChargeIntent.NORMAL)):

                raise ValueError(
                    "Native model stage requires one full NORMAL owner, then passive review")
        if stage["operation"] in ("bw_discharge","capacity") and (
                stage.get("method_profile",{}).get("kind")!="d18"):
            raise ValueError("physical D18 method requires exact pinned parameters")
        if stage["operation"]=="step":
            # Parent START must not accept a FINISH preview lacking independent
            # watchdog/through-OFF proof.
            recipe=catalog.library.load(
                stage["recipe"]["name"],stage["recipe"]["version"])
            if stage["id"] in postload_steps:
                # The original Step runner must positively retire the
                # electrical treatment with physical R18 OFF before
                # D18 may enable the following independently prepared MAIN.
                # A timed advisory result is NOT an OFF command.
                from runtime.charge.programs.recipe_preflight import inspect_recipe
                if (not inspect_recipe(recipe).admissible_structure
                        or not any(command["action"]=="set"
                                   for command in recipe.steps)
                        or recipe.steps[-1]["action"]!="off"):
                    raise ValueError(
                        "postload Step requires bounded original SET and terminal OFF")
                from application.research_postload_step_owner import check_postload_normal_workpoints
                check_postload_normal_workpoints(
                    recipe=recipe,profile=pending.profile,
                    capacity_ah=pending.capacity_ah)
            # A method-specific scientific current/voltage ceiling is also
            # an admission ceiling for every future SET, not merely a
            # measurement limit checked AFTER the first energized tick.
            # The physical recipe envelope remains independently tighter.
            for instruction in recipe.steps:
                if instruction["action"]!="set":
                    continue
                params=instruction["params"]
                if ("current_a" in stage["limits"]
                        and params["current_a"]>stage["limits"]["current_a"]):
                    raise ValueError("pinned Step Iset exceeds research stage current bound")
                if ("voltage_v" in stage["limits"]
                        and params["voltage_v"]>stage["limits"]["voltage_v"]):
                    raise ValueError("pinned Step Uset exceeds research stage battery U bound")
                if ("output_voltage_v" in stage["limits"]
                        and params["voltage_v"]>stage["limits"]["output_voltage_v"]):
                    raise ValueError("pinned Step Uset exceeds research stage output U bound")
            from application.manufacturer_finish_existing_owner import (
                requires_physical_finish_admission,
            )
            if requires_physical_finish_admission(recipe):
                from application.research_r01_existing_owner import is_r01_step
                if (not is_r01_step(stage)
                        or recipe.recipe_id.startswith("finish_")):
                    raise ValueError("model FINISH requires separate original physical owner")
                # R01 is not manufacturer FINISH: only an independently
                # reviewed battery-specific CV RECOVERY Step. It remains
                # nonenergizing until the ORIGINAL budget/ExecutionPort
                # preflight in start_research_nonenergizing accepts its
                # exact source. No generic copied current-tail bypass.

    plan=bind_research_sequence(program,reviewed_discharge_profiles={})
    return ResearchStartPreparation(program,plan)


async def start_research_nonenergizing(
    app,event,pending,*,port,snapshot,live,service_review,review_scope,
)->StartTransactionOutcome:
    """Called ONLY under the same START owner-wide lock and common preflight."""
    message=getattr(event,"message",None) or event
    context=getattr(event,"context",None)
    trace_id=str(getattr(context,"trace_id","") or "")
    def denied(reason,*,uncertain=False,off=False):
        return StartTransactionOutcome(
            trace_id=trace_id,started=False,contained=uncertain,
            session_contained=uncertain,output_off_confirmed=off,
            persistence_status=(StartPersistenceStatus.OUTCOME_UNCERTAIN if uncertain
                                else StartPersistenceStatus.NOT_ATTEMPTED),
            reason=reason)
    from runtime.charge import persistence as session_persistence
    session_path=session_persistence.SESSION_FILE
    try:
        prepared=prepare_research_start(app,pending)
        from application.research_method_reviews import (
            select_original_method_reviews,
        )
        from pb_domain import ChargeIntent
        method_reviews=(
            await select_original_method_reviews(
                prepared.program,profile=pending.profile,
                capacity_ah=pending.capacity_ah)
            if pending.intent is ChargeIntent.NORMAL else ())
        from application.research_mix_existing_owner import (
            preflight_original_research_mix,
        )
        from application.research_mix_existing_owner import reviewed_mix_pair
        pair=reviewed_mix_pair(prepared.program)
        if pair is not None and method_reviews:
            from types import SimpleNamespace
            from application.start_service_review import StartServiceReview
            from runtime.charge.evidence.service_assessment import RecoveryReview
            chosen=next((x for x in method_reviews
                         if x.stage_id==pair[0]["id"]),None)
            if chosen is None:
                raise ValueError("MIX original independently reviewed method absent")
            local_pending=SimpleNamespace(**vars(pending))
            local_pending.intent=ChargeIntent(chosen.intent)
            local_service=StartServiceReview(
                RecoveryReview.CANDIDATE_REVIEWED,chosen.review_id)
            await preflight_original_research_mix(
                program=prepared.program,pending=local_pending,
                service_review=local_service)
        else:
            await preflight_original_research_mix(
                program=prepared.program,pending=pending,
                service_review=service_review)
        from application.research_desulf_existing_owner import (
            preflight_original_research_desulf,
        )
        if method_reviews and any(
                x["operation"]=="desulf" for x in prepared.program["stages"]):
            from types import SimpleNamespace
            from application.start_service_review import StartServiceReview
            from runtime.charge.evidence.service_assessment import RecoveryReview
            desulf_id=next(x["id"] for x in prepared.program["stages"]
                           if x["operation"]=="desulf")
            selected=next((x for x in method_reviews
                           if x.stage_id==desulf_id),None)
            if selected is None:
                raise ValueError("original DESULF local approval unavailable")
            local_pending=SimpleNamespace(**vars(pending))
            local_pending.intent=ChargeIntent(selected.intent)
            local_service=StartServiceReview(
                RecoveryReview.CANDIDATE_REVIEWED,selected.review_id)
            desulf_source=await preflight_original_research_desulf(
                app=app,pending=local_pending,port=port,
                program=prepared.program,service_review=local_service,
                review_scope=selected.scope)
        else:
            desulf_source=await preflight_original_research_desulf(
                app=app,pending=pending,port=port,program=prepared.program,
                service_review=service_review,review_scope=review_scope)
        from application.research_r01_existing_owner import (
            preflight_original_research_r01,
        )
        r01_source=await preflight_original_research_r01(
            app=app,port=port,program=prepared.program,
            method_reviews=method_reviews)
        if r01_source is not None:
            if desulf_source is not None and desulf_source is not r01_source:
                raise ValueError("reviewed Step stages require one original port")
            desulf_source=r01_source
        if any(s["operation"] in ("capacity","bw_discharge")
               for s in prepared.program["stages"]):
            paired=getattr(app,"_research_discharge_owner",None)
            if (paired is None or getattr(paired,"port",None) is not port
                    or getattr(paired,"physical_acceptance_proven",False) is not True
                    or not callable(getattr(paired,"advance",None))
                    or not callable(getattr(paired,"stop",None))
                    or (any(s["operation"]=="native" for s in prepared.program["stages"])
                        and (not callable(getattr(paired,"prepare_charge_path",None))
                             or not callable(getattr(paired,"read_charge_path",None))))):
                raise ValueError("paired D18/BW owner is not accepted for this original START")
        # Reuse the preflighted registered-battery disposition from the outer
        # START transaction; the same original port proves Output OFF.
        if snapshot.output_on or not service_review.allowed:
            raise ValueError("research admission requires existing OFF and service review")
        now=float(app.time.time())
        from application.research_capacity_preparation import preflight_capacity_preparation
        capacity_binding=await preflight_capacity_preparation(
            app,pending,prepared.program,started_at_s=now)
        host=app.charge_controller
        candidate=type(host)(
            app.hass,getattr(host,"notify",None),
            host_configuration=host.host_configuration,
            battery_id=pending.battery_id,recovery_intent=pending.intent,
            condition_before=pending.condition,
        )
        candidate.configure_recovery_context(
            battery_id=pending.battery_id,intent=pending.intent,
            condition_before=pending.condition)
        identity=new_trace_identity(candidate,now=now)
        candidate.start(pending.profile,int(round(pending.capacity_ah)),
                        now_s=now,clear_session=False,trace_identity=identity)
        candidate._research_sequence_cursor=SequenceCursor(prepared.plan)
        if method_reviews:
            candidate._research_method_reviews=method_reviews
            if pair is not None and pending.intent is ChargeIntent.NORMAL:
                candidate._research_original_start_intent=pending.intent.value
        candidate._research_initial_review_id=service_review.review_id
        from application.recipe_policy import chemistry_for_profile
        from pb_domain import ChargeContext,BatteryIdentity
        from recipe_engine import select_recipe_envelope
        envelope=select_recipe_envelope(ChargeContext(
            identity=BatteryIdentity(
                battery_id=pending.battery_id,
                chemistry=chemistry_for_profile(pending.profile),
                nominal_capacity_ah=float(pending.capacity_ah)),
            intent=pending.intent,condition=pending.condition),
            expert_high_voltage=False)
        from application.research_finish_existing_owner import (
            preflight_original_research_finish,
        )
        finish_plan=await preflight_original_research_finish(
            program=prepared.program,app=app,pending=pending,
            candidate=candidate,port=port,started_at_s=now,
            voltage_ceiling_v=float(envelope.voltage_ceiling_v))
        from application.research_finish_visit_plans import bind_original_finish_visit_plans
        finish_visit_plans=(bind_original_finish_visit_plans(prepared.program,finish_plan)
                            if finish_plan is not None else None)
        if (capacity_binding is not None and finish_plan is not None
                and finish_plan.review!=capacity_binding.review.evidence.manufacturer_finish_review):
            raise ValueError("CAPACITY model FINISH review changed during START")
        if service_review.review_id is not None:
            from runtime.charge.evidence.service_assessment import bind_service_review
            candidate._service_review_binding=bind_service_review(
                candidate,review_id=service_review.review_id,scope=review_scope)
        # Project the *same* original data before START_PENDING; never project
        # a pending wrapper as if it were the preceding canonical session.
        path=Path(session_path)
        before=path.read_bytes() if path.exists() else None
        with tempfile.TemporaryDirectory(prefix="rd6018-research-start-") as root:
            projected=Path(root)/"charge_session.json"
            if before is not None:
                projected.write_bytes(before)
            candidate_doc=project_session_document(
                candidate,snapshot.battery_voltage_v,snapshot.current_a,
                float(app._safe_float(live.get("ah"))),
                session_file=str(projected),now_s=now,new_start_target=True)
        if candidate_doc is None or (
                path.read_bytes() if path.exists() else None)!=before:
            raise RuntimeError("composite detached projection changed canonical preimage")
        if not host.is_active and getattr(host,"_main_current_guard",None) is not None:
            from application.start_transaction_service import (
                retire_previous_guard_for_start,
            )
            if not retire_previous_guard_for_start(host,session_file=path):
                raise RuntimeError("previous guarded owner not safely retired")
    except (ValueError,TypeError,KeyError,OSError,RuntimeError,AttributeError) as exc:
        await message.answer("Составной START отклонён до Output ON: "+str(exc),
                             parse_mode=None)
        return denied(str(exc))

    transaction_id=uuid.uuid4().hex
    begin=begin_start_pending(
        candidate_doc,transaction_id=transaction_id,path=session_path)
    if begin.status is not StartPendingStatus.COMMITTED:
        port.session_recovery_guard.quarantine("research_start_pending_unsettled")
        return denied("research_start_pending_not_committed",uncertain=True)
    raw,wrapper,error=read_start_pending(session_path)
    if error or wrapper!=begin.pending or raw!=begin.pending_raw:
        port.session_recovery_guard.quarantine("research_start_pending_readback")
        return denied("research_start_pending_readback_unverified",uncertain=True)

    def rollback():
        result=finish_start_pending(
            raw,wrapper,action=StartPendingAction.ROLLBACK,path=session_path)
        actual=path.read_bytes() if path.exists() else None
        return (result.status is StartPendingStatus.COMMITTED and actual==before)
    try:
        host._existing_recipe_execution_binding=None
        host._native_recipe_session_selection=None
        host._step_recipe_session_identity=None
        host._research_sequence_cursor=None
        host.configure_recovery_context(
            battery_id=pending.battery_id,intent=pending.intent,
            condition_before=pending.condition)
        host.start(pending.profile,int(round(pending.capacity_ah)),
                   now_s=now,clear_session=False,trace_identity=identity)
        host._research_sequence_cursor=SequenceCursor(prepared.plan)
        if method_reviews:
            host._research_method_reviews=method_reviews
            if pair is not None and pending.intent is ChargeIntent.NORMAL:
                host._research_original_start_intent=pending.intent.value
        host._research_initial_review_id=service_review.review_id
        host._research_diagnostics_accepted=True
        host._research_session_id=host._v2_trace_session_id
        host._research_trace_id=trace_id or (
            "research:"+host._v2_trace_session_id)
        host._research_recipe_library=app._user_recipe_catalog.library
        host._research_native_library=NativeRecipeDraftLibrary(
            app._user_recipe_catalog.library.root.parent/"native_recipe_drafts")
        host._research_cap_current=app._cap_current
        # The ORIGINAL Step/FINISH owner consults host._cap_current.
        # Bind the already-authoritative application current cap once;
        # D34 never supplies an independent or weaker threshold.
        host._cap_current=app._cap_current
        host._research_execution_port=port
        host._research_discharge_owner=getattr(app,"_research_discharge_owner",None)
        host._research_capacity_binding=capacity_binding
        host._research_capacity_main_endpoint=None
        host._research_capacity_finish_binding=None
        host._research_capacity_full_charge=None
        host._research_native_terminal_off=None
        host._model_finish_continuation=finish_plan
        host._research_model_finish_plan=finish_plan
        host._research_finish_visit_plans=finish_visit_plans
        host._research_finish_completion=None
        host._research_mix_live_proof=None
        host._research_mix_completed=None
        host._research_desulf_budget_source=desulf_source
        host._research_desulf_completed=None
        host._research_desulf_edge_deadline=None
        host._research_desulf_edge_off_upper_s=None
        host._research_desulf_edge_bound_reference=None
        host._research_voltage_ceiling_v=float(envelope.voltage_ceiling_v)
        if method_reviews:
            host._research_base_voltage_ceiling_v=float(envelope.voltage_ceiling_v)
        from application.execution_intent.models import SafetyContext
        host._research_safety_context=SafetyContext(
            telemetry_state="FRESH",lease_state="V2_PHYSICAL_OWNER",
            verification_state="REQUIRED",limits_reference="recipe_envelope")
        host._research_started_monotonic=time.monotonic()
        host._research_stage_started_monotonic=host._research_started_monotonic
        host._research_stage_binding=None
        host._research_stage_samples=[]
        host._research_discharge_tick=None
        host._research_last_off_receipt=None
        host._research_off_pending=None
        host._research_native_enable_pending=None
        host._research_native_stage_binding=None
        if service_review.review_id is not None:
            from runtime.charge.evidence.service_assessment import bind_service_review
            host._service_review_binding=bind_service_review(
                host,review_id=service_review.review_id,scope=review_scope)
        with tempfile.TemporaryDirectory(prefix="rd6018-research-live-") as root:
            projected=Path(root)/"charge_session.json"
            if before is not None:
                projected.write_bytes(before)
            live_doc=project_session_document(
                host,snapshot.battery_voltage_v,snapshot.current_a,
                float(app._safe_float(live.get("ah"))),
                session_file=str(projected),now_s=now,new_start_target=True)
        if live_doc!=candidate_doc:
            raise RuntimeError("research detached/live start mismatch")
        committed=finish_start_pending(
            raw,wrapper,candidate_doc,action=StartPendingAction.COMMIT,
            path=session_path)
        check,still_pending,read_error=read_start_pending(session_path)
        if (committed.status is not StartPendingStatus.COMMITTED
                or not canonical_candidate_readback_matches(
                    candidate_doc,generation=wrapper["generation"],
                    observed_raw=check,pending_envelope=still_pending,
                    read_error=read_error)):
            raise RuntimeError("nonenergizing START commit/readback uncertain")
    except BaseException as exc:
        # Never roll back unknown physical state; no enable was issued here.
        try:
            host.stop(clear_session=False)
        except Exception:
            pass
        host._research_sequence_cursor=None
        confirmed=rollback()
        if not confirmed:
            port.session_recovery_guard.quarantine(
                "research_start_commit_or_rollback_uncertain")
        if isinstance(exc,asyncio.CancelledError):
            raise
        await message.answer(
            "Составной START остановлен до Output ON: "+str(exc),
            parse_mode=None)
        # A successful CAS rollback proves file bytes, not a NEW physical
        # Output OFF receipt. The original preflight observed OFF but did
        # not execute an independent disable transaction.
        return denied(str(exc),uncertain=not confirmed,off=False)

    await message.answer(
        f"Программа {prepared.program['id']} v{prepared.program['version']} "
        f"принята в штатную сессию {host._v2_trace_session_id}. "
        "Начальная диагностика при Output OFF; физическое включение "
        "только при подтверждённом допуске соответствующего этапа.",
        parse_mode=None)
    return StartTransactionOutcome(
        trace_id=trace_id,started=True,output_off_confirmed=False,
        persistence_status=StartPersistenceStatus.COMMITTED,
        reason="research_composite_nonenergizing_started")
