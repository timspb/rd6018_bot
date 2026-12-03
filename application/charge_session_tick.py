"""Application orchestration for one automatic charge-session tick.

Stage policy and physical execution remain in their existing domain owners.
This use case only sequences observation, evidence, authority, persistence, and
the resulting data-only action batch for the single active session.
"""

from __future__ import annotations

import logging
import math
import time
from typing import Any, Dict, Optional

from application.recipe_policy import chemistry_for_profile
from application.recipe_tick_observer import observe_recipe_tick
from application.charge_stage_tick import apply_charge_stage_authority, run_charge_stage_tick
from application.production_session_extensions import (
    apply_continuous_tail_hold,
    auto_operator_reason_text,
    capture_cooling_pause,
    operatorize_notification,
    resume_cooling_pause,
    runtime_signal_snapshot,
)
from mix_active_authority import MixActiveAuthorityError, mix_authority_session_id
from runtime.charge.diagnostics import refresh_stored_diagnostics
from runtime.charge.runtime.cooling_guard import finite, validate_cooling_pause
from recovery_session import RecoveryTracePoint
from runtime.charge.evidence.first_stage import FirstStageAssessment, FirstStageState, MainSampleEvidenceInput
from runtime.charge.evidence.trace_context import (
    SignalContextInput,
    TracePointInput,
    build_shadow_metadata,
    build_signal_context,
    build_trace_point_metadata,
    finite_or_nan,
    log_analysis_events,
    operator_journal_signal_event,
    normalize_output_on,
    recovery_trace_context as build_recovery_trace_context,
)
from runtime.charge.runtime.stop_diagnose import apply_stop_and_diagnose
from runtime.charge.strategy.main_variables import (
    AGM_PLATEAU_REQUIRED_MINUTES,
    PLATEAU_EVIDENCE_WINDOW_MINUTES,
    STANDARD_PLATEAU_REQUIRED_MINUTES,
)
from runtime.charge.runtime.stage_authority import is_authoritative_charge_stage
from signal_analyzer import SignalEvent


logger = logging.getLogger("rd6018.application.charge_tick")


async def refresh_pre_tick_diagnostics(host: Any) -> None:
    """Refresh stored diagnostic inputs before automatic decisions."""
    if hasattr(host, "_diagnostic_context"):
        await refresh_stored_diagnostics(host)


async def run_charge_session_tick(
    host: Any,
    voltage: float,
    current: float,
    temp_ext: Optional[float],
    is_cv: bool,
    ah: float,
    output_is_on: Optional[Any] = None,
    manual_off_active: bool = False,
    is_cc: Optional[bool] = None,
    manual_active: bool = False,
    native_live: Optional[Dict[str, Any]] = None,
    main_sample_transition: bool = False,
) -> Dict[str, Any]:
    """Run application tick plus production Cooling pause/resume orchestration."""
    host._analytical_conclusion = None
    from application.relaxation_observation import invalidate_rest_observation
    if main_sample_transition:
        invalidate_rest_observation(host)
    if getattr(host, "_recipe_observation_binding", None) is not None:
        observe_recipe_tick(host, timestamp_s=time.time(), voltage=voltage,
                            current=current, temperature=temp_ext)
    if bool(getattr(host, "_guarded_restore_activated_off", False)):
        # An admitted guarded session is software-active only. It cannot enter
        # background decision/setpoint/enable orchestration without a separate
        # physical resume owner; this sprint deliberately provides no clear.
        invalidate_rest_observation(host)
        host.last_update_time = time.time()
        return {}
    authority_suspended = getattr(host, "_pb_background_suspended", None)
    if callable(authority_suspended) and authority_suspended():
        invalidate_rest_observation(host)
        host.last_update_time = time.time()
        return {}
    if (getattr(host,"_research_sequence_cursor",None) is not None
            and getattr(host,"_research_native_delegating",False) is not True):
        # D34 shares this original session tick and ExecutionPort lock.
        # Absolutely no fall-through into ordinary auto/PREP/MAIN selection.
        from application.research_program_tick import run_existing_research_tick
        from application.execution_port import get_or_create_execution_port
        port=getattr(host,"_research_execution_port",None)
        if port is None:
            return {"turn_off":True,"log_event":"RESEARCH_STOP | execution_port_missing"}
        return await run_existing_research_tick(
            host,port=port,native_live=native_live,
            voltage=voltage,current=current,temp_ext=temp_ext,ah=ah,
            output_is_on=output_is_on,is_cv=is_cv,is_cc=is_cc,
            manual_active=manual_active,manual_off_active=manual_off_active,
            main_sample_transition=main_sample_transition)
    recipe_binding = getattr(host, "_existing_recipe_execution_binding", None)
    step_identity = getattr(host,"_step_recipe_session_identity",None)
    if step_identity is not None and host.is_active:
        from runtime.charge.programs.step_session_identity import bind_step_session
        try:
            valid_step=(recipe_binding is not None and
                        bind_step_session(host,recipe_binding.session.recipe)==step_identity
                        and recipe_binding.session.identity.session_id==step_identity.session_id)
        except (AttributeError,TypeError,ValueError):
            valid_step=False
        if not valid_step:
            host.last_update_time=time.time()
            return {"turn_off":True,"log_event":"RECIPE_STOP | DATA_INVALID"}
    if recipe_binding is not None:
        # Mutually exclusive with the legacy stage decision loop.
        from application.recipe_existing_session import ExistingRecipeBinding, advance_in_existing_session
        if not host.is_active:
            host._existing_recipe_execution_binding = None
            return {}
        if not isinstance(recipe_binding, ExistingRecipeBinding):
            raise RuntimeError("invalid recipe execution binding")
        values = {"voltage": voltage, "current": current}
        if temp_ext is not None:
            values["temperature"] = temp_ext
        if getattr(host, '_recipe_tick_fault', None) is not None:
            host.last_update_time = time.time()
            # Retry only containment, never the uncertain recipe command.
            return {"turn_off": True}
        from application.analytical_observation import publish_recipe_observation, invalidate_recipe_observation
        observation_live = native_live if native_live is not None else {
            "battery_voltage": voltage, "current": current, "temp_ext": temp_ext,
            "is_cv": is_cv, "is_cc": is_cc, "switch": output_is_on, "ah": ah,
        }
        publish_recipe_observation(host, recipe_binding, observation_live,
                                   now_s=time.time(),now_monotonic=time.monotonic(),
                                   interrupted=main_sample_transition)
        try:
            # FINISH is an exact-model extension of this SAME existing stage
            # owner. An unqualified observation never advances the physical
            # current-tail transition. There is NO production evidence grant.
            finish_owner=getattr(recipe_binding,"manufacturer_finish_owner",None)
            if finish_owner is not None:
                from application.manufacturer_finish_existing_owner import FinishExistingOwner
                from runtime.charge.programs.recipe_engine import RecipeStepStop
                if not isinstance(finish_owner,FinishExistingOwner):
                    raise RecipeStepStop("SAFETY_STOP")
                active_step=recipe_binding.session.state.step
                if active_step is None:
                    # An uninitialized durable runner is the ORIGINAL
                    # first SET, not an already energized CV tail. It must
                    # pass the independently proved physical-on envelope
                    # BEFORE the existing port is allowed to enable Output.
                    from math import isfinite
                    bound=finish_owner.energization_lower_bound_s
                    latency=finish_owner.physical_off_upper_s
                    if (finish_owner.physical_guard_proven is not True
                            or type(bound) not in (int,float)
                            or type(latency) not in (int,float)
                            or not isfinite(bound) or not isfinite(latency)
                            or bound<=0 or latency<=0):
                        raise RecipeStepStop("DATA_INVALID")
                    if getattr(host,"_model_finish_continuation_active",False) is True:
                        from application.main_finish_continuation import (
                            revalidate_existing_finish_physical_contract,
                        )
                        current_envelope=await revalidate_existing_finish_physical_contract(
                            recipe_binding.port,
                            getattr(host,"_model_finish_bound_plan",None))
                        if current_envelope is None:
                            raise RecipeStepStop("DATA_INVALID")
                        finish_owner.physical_off_upper_s=min(
                            finish_owner.physical_off_upper_s,
                            current_envelope[0])
                        finish_owner.physical_guard_source_reference=current_envelope[1]
                    from application.recipe_existing_session import verify_recipe_pause
                    recipe_binding.pause_native_cursor=verify_recipe_pause(
                        native_live or {},output_is_on,
                        now_monotonic=time.monotonic(),
                        previous=recipe_binding.pause_native_cursor,
                        after_monotonic=getattr(host,
                            "_recipe_analysis_after_monotonic",None),
                    )
                    if getattr(host,"_model_finish_continuation_active",False) is True:
                        from application.main_finish_continuation import (
                            arm_existing_finish_watchdog,
                        )
                        # ARM is acknowledged BEFORE the original first SET/ON.
                        # No implicit repeat if Native transport is uncertain.
                        await arm_existing_finish_watchdog(host,recipe_binding)
                elif active_step.step_index==0:
                    finish_progress=finish_owner.decide(
                        session=recipe_binding.session,
                        voltage_v=voltage,current_a=current,
                        native_live=native_live,now_monotonic=time.monotonic(),
                        now_s=time.time())
                    if finish_progress is False:
                        # Real observed electrical parameters are preserved;
                        # we do NOT falsify the current to trick the recipe
                        # engine into withholding an early FINISH endpoint.
                        host.last_update_time=time.time()
                        return {}
            # OFF/WAIT is a diagnostic observation, not a historical receipt.
            # The production caller already has the Native report; do not poll
            # or introduce another owner. Missing/stale R18 cannot advance.
            step_state = recipe_binding.session.state.step
            if step_state is not None:
                from application.recipe_existing_session import verify_recipe_pause
                steps = recipe_binding.session.recipe.steps
                if (step_state.step_index < len(steps)
                        and steps[step_state.step_index]["action"] in {"off", "wait"}):
                    # No Native report is DATA_INVALID, not an exemption from
                    # the OFF/REST prerequisite. Otherwise a disconnected
                    # observer can advance WAIT and issue the next SET/ON.
                    recipe_binding.pause_native_cursor = verify_recipe_pause(
                        native_live or {}, output_is_on,
                        now_monotonic=time.monotonic(),
                        previous=recipe_binding.pause_native_cursor,
                        after_monotonic=getattr(host,
                            "_recipe_analysis_after_monotonic",None),
                    )
            updated, receipt = await advance_in_existing_session(
                recipe_binding.session, host=host, port=recipe_binding.port,
                now_s=time.time(), measurements=values,
                safety_context=recipe_binding.safety_context,
                voltage_ceiling_v=recipe_binding.voltage_ceiling_v,
                state_path=recipe_binding.state_path,
                journal_path=recipe_binding.journal_path,
                measurement_path=recipe_binding.measurement_path,
                reviewed_budget=recipe_binding.reviewed_budget,
                strict_off_proof=(finish_owner is not None
                                  or recipe_binding.reviewed_budget is not None),
            )
        except Exception as exc:
            from runtime.charge.programs.recipe_engine import RecipeStepStop
            invalidate_recipe_observation(host,after_monotonic=time.monotonic())
            host._recipe_tick_fault = f"{type(exc).__name__}: {exc}"
            logger.exception("Recipe tick stopped; no automatic fallback")
            host.last_update_time = time.time()
            reason = exc.reason if isinstance(exc, RecipeStepStop) else "SAFETY_STOP"
            return {"turn_off": True, "log_event": f"RECIPE_STOP | {reason}",
                    "notify": "Рецепт остановлен. Запрошен OFF; подтверждения пока нет. " + host._recipe_tick_fault[:250]}
        if receipt is not None or updated.state.step != recipe_binding.session.state.step:
            invalidate_recipe_observation(host,after_monotonic=time.monotonic())
        recipe_binding.session = updated
        if finish_owner is not None and receipt is not None:
            if (updated.state.step is not None
                    and updated.state.step.step_index==1
                    and finish_owner.endpoint_off_requested):
                finish_owner.endpoint_off_verified=(
                    receipt.verified and receipt.output_off)
                if (finish_owner.endpoint_off_verified
                        and isinstance(receipt.native_off_witness_reference,str)
                        and receipt.native_off_witness_reference.startswith(
                            "execution-port-off:")):
                    finish_owner.endpoint_off_witness_reference=(
                        receipt.native_off_witness_reference)
        if (finish_owner is not None and updated.state.completed
                and receipt is not None and receipt.verified
                and receipt.output_off
                and isinstance(receipt.native_off_witness_reference,str)
                and receipt.native_off_witness_reference.startswith(
                    "execution-port-off:")):
            finish_owner.terminal_off_witness_reference=(
                receipt.native_off_witness_reference)
        if receipt is not None and updated.state.pending is not None:
            host._recipe_tick_fault = "unverified_recipe_receipt"
            host.last_update_time = time.time()
            return {"turn_off": True, "log_event": "RECIPE_STOP | SAFETY_STOP",
                    "notify": "Команда не подтверждена. Запрошен OFF."}
        completed_actions={}
        if updated.state.completed:
            if finish_owner is not None:
                if not finish_owner.endpoint_off_verified:
                    raise RuntimeError("finish_terminal_off_not_proven")
                completed_actions["log_event"]="FINISH_ELECTRICAL_ENDPOINT_OFF_CONFIRMED"
                completed_actions["notify"]=(
                    "Reviewed manufacturer FINISH electrical endpoint reached "
                    "and Output OFF verified. Battery function/chemistry and "
                    "manufacturer finish completion remain independent reviews.")
            if getattr(host,"_model_finish_continuation_active",False) is True:
                # One original NORMAL START: MAIN OFF -> model FINISH -> final
                # strict Native R18 OFF -> existing canonical terminal CAS.
                # A generic OFF ACK cannot replace the final physical witness.
                from application.main_finish_continuation import (
                    finish_model_normal_terminal,
                )
                terminal_ok=False
                try:
                    terminal_ok=finish_model_normal_terminal(
                        host,binding=recipe_binding,
                        native_terminal_off_witness=(
                            finish_owner.terminal_off_witness_reference),
                        observed_at_s=time.time(),
                        voltage=voltage,current=current,ah=ah,
                    )
                except Exception:
                    logger.exception("Model FINISH terminal CAS failed after physical OFF")
                if not terminal_ok:
                    # No more ON, no inferred REST, no second START.
                    host.stop(clear_session=False)
                    host._existing_recipe_execution_binding=None
                    host.last_update_time=time.time()
                    return {
                        "log_event":"MODEL_FINISH_TERMINAL_PROVENANCE_UNAVAILABLE",
                        "notify":"FINISH Output OFF verified, but the canonical "
                                 "terminal evidence was not persisted; "
                                 "capacity preparation is unqualified.",
                    }
                from application.main_finish_continuation import (
                    clear_existing_finish_watchdog_after_off,
                )
                try:
                    watchdog_cleared=await clear_existing_finish_watchdog_after_off(
                        host,recipe_binding)
                except Exception:
                    watchdog_cleared=False
                    logger.exception("FINISH watchdog CLEAR uncertain after verified OFF")
                # The physical FINISH OFF and canonical terminal CAS are done.
                # A failed CLEAR must not unlock ON or trigger another START.
                if not watchdog_cleared:
                    completed_actions["log_event"]="FINISH_WATCHDOG_CLEAR_UNCONFIRMED"
                    completed_actions["notify"]=(
                        "FINISH Output OFF verified; edge watchdog CLEAR is "
                        "unconfirmed. Future ON may remain inhibited. "
                        "Explicit operator reconciliation required.")
                if getattr(host,"_research_model_finish_plan",None) is not None:
                    from application.research_finish_existing_owner import (
                        capture_original_finish_completion,
                    )
                    qualified=capture_original_finish_completion(
                        host,recipe_binding,
                        watchdog_cleared=watchdog_cleared)
                    if qualified and getattr(host,"_research_capacity_binding",None) is not None:
                        host._research_capacity_finish_binding=recipe_binding
                    if not qualified:
                        completed_actions["log_event"]=(
                            "RESEARCH_MODEL_FINISH_REVIEW_REQUIRED")
                        completed_actions["notify"]=(
                            "Original FINISH physical terminal is OFF, but "
                            "method completion/watchdog proof is incomplete. "
                            "No subsequent research power stage is admitted.")
                host._model_finish_continuation_active=False
                host._existing_recipe_execution_binding=None
                host.last_update_time=time.time()
                return completed_actions
            # Legacy standalone recipe completion retains original lifecycle.
            host.stop(clear_session=True)
            host._existing_recipe_execution_binding = None
        host.last_update_time = time.time()
        return completed_actions
    production_cooling = hasattr(host, "_v2_cooling_pause")
    if production_cooling and host.is_active and host.battery_type != host.PROFILE_CUSTOM:
        host._last_hourly_report = time.time()

    stage_before = host.current_stage
    pause_before = (
        dict(host._v2_cooling_pause)
        if isinstance(getattr(host, "_v2_cooling_pause", None), dict)
        else None
    )
    if production_cooling and stage_before == host.STAGE_COOLING:
        valid, reason = validate_cooling_pause(host, pause_before)
        if not valid:
            return _fail_closed_cooling_actions(host, reason)

    safe_wait_start_before = None
    pre_target = (0.0, 0.0)
    pre_stage_start = pre_stage_start_ah = 0.0
    pre_finish = pre_hold_since = pre_hold_current = None
    pre_cv_since = pre_tail_since = None
    pre_runtime_signal: Dict[str, Any] = {}
    if production_cooling:
        safe_wait_start_before = (
            finite(getattr(host, "_safe_wait_start", None))
            if stage_before == host.STAGE_SAFE_WAIT
            else None
        )
        try:
            pre_target = tuple(float(value) for value in host._get_target_v_i(temp_ext))
        except Exception:
            pre_target = (
                float(getattr(host, "_cooling_target_v", None) or 0.0),
                float(getattr(host, "_cooling_target_i", None) or 0.0),
            )
        pre_stage_start = float(host.stage_start_time or 0.0)
        pre_stage_start_ah = float(host._stage_start_ah or 0.0)
        pre_finish = host.finish_timer_start
        pre_hold_since = host._first_stage_hold_since
        pre_hold_current = host._first_stage_hold_current
        pre_cv_since = host._cv_since
        pre_tail_since = host._v2_continuous_tail_since
        pre_runtime_signal = runtime_signal_snapshot(host)

    actions = await _run_charge_session_tick_body(
        host, voltage, current, temp_ext, is_cv, ah,
        output_is_on=output_is_on,
        manual_off_active=manual_off_active,
        is_cc=is_cc,
        manual_active=manual_active,
        native_live=native_live, main_sample_transition=main_sample_transition,
    )
    if not production_cooling:
        return actions

    now = float(host.last_update_time or time.time())
    if stage_before != host.STAGE_COOLING and host.current_stage == host.STAGE_COOLING:
        capture_cooling_pause(
            host,
            entered_at=now,
            source_stage=stage_before,
            source_stage_start_time=pre_stage_start,
            source_stage_start_ah=pre_stage_start_ah,
            source_target=pre_target,
            source_finish_timer_start=pre_finish,
            source_first_hold_since=pre_hold_since,
            source_first_hold_current=pre_hold_current,
            source_cv_since=pre_cv_since,
            source_tail_since=pre_tail_since,
            source_runtime_signal=pre_runtime_signal,
        )
        if stage_before == host.STAGE_SAFE_WAIT:
            if safe_wait_start_before is None or safe_wait_start_before <= 0:
                return _fail_closed_cooling_actions(host, "safe_wait_cooling_capture_failed")
            pause = dict(host._v2_cooling_pause or {})
            pause["source_safe_wait_start"] = float(safe_wait_start_before)
            host._v2_cooling_pause = pause
            valid, reason = validate_cooling_pause(host, pause)
            if not valid:
                return _fail_closed_cooling_actions(host, reason)
        host._save_session(float(voltage), float(current), float(ah))
    elif stage_before == host.STAGE_COOLING and host.current_stage != host.STAGE_COOLING:
        resume_cooling_pause(host, resumed_at=now)
        if host.current_stage == host.STAGE_SAFE_WAIT:
            assert pause_before is not None
            entered_at = float(pause_before["entered_at"])
            source_safe_wait_start = float(pause_before["source_safe_wait_start"])
            cooling_duration = max(0.0, float(now) - entered_at)
            host._safe_wait_start = source_safe_wait_start + cooling_duration
            for key in ("turn_on", "set_voltage", "set_current", "set_ovp", "set_ocp"):
                actions.pop(key, None)
            actions["turn_off"] = True
            actions["notify"] = (
                "🌡 АКБ остыла до порога возобновления. SAFE_WAIT продолжается с "
                "замороженным таймером; Output остаётся OFF."
            )
            actions["log_event"] = "COOLING -> SAFE_WAIT | OUTPUT_OFF_PRESERVED"
        host._save_session(float(voltage), float(current), float(ah))

    if isinstance(actions.get("notify"), str):
        actions["notify"] = operatorize_notification(
            actions["notify"],
            reasons=auto_operator_reason_text(host),
        )
    return actions


def _fail_closed_cooling_actions(host: Any, reason: str) -> Dict[str, Any]:
    try:
        host.stop(clear_session=True)
    except Exception:
        pass
    return {
        "emergency_stop": True,
        "turn_off": True,
        "log_event": f"V2_COOLING_FAIL_CLOSED | {reason}",
        "notify": (
            "🛑 <b>Cooling restore/resume заблокирован.</b> "
            f"Причина: <code>{reason}</code>. Output должен оставаться OFF; "
            "автоматическое продолжение сессии отменено."
        ),
    }


def _observe_efb_recovery_plateau_shadow(
    host: Any, *, stage_before: str, timestamp_s: float,
    voltage: float, current: float, temp_ext: float | None,
    target_before: float | None, is_cv: bool, output_is_on: Any,
    actions: dict[str, Any],
) -> None:
    """Collect advisory EFB Recovery plateau evidence without stage or actuator authority."""
    # EFB Recovery plateau observation is evidence-only and does not
    # independently select or mutate the stage. Its verdict is passed to
    # the existing stage authority and MAIN policy below.
    try:
        from runtime.charge.evidence.recovery_plateau_observer import RecoveryPlateauObserver
        from runtime.charge.programs.native_recipe_session import native_target_parameters
        from runtime.charge.evidence.recovery_plateau_policy import PlateauRecipe
        from runtime.charge.evidence import recovery_plateau_variables as pv
        cfg = native_target_parameters(host, "MAIN_POLICY")
        recipe = PlateauRecipe(
            min_window_minutes=cfg.get("min_window_minutes", pv.MIN_WINDOW_MINUTES.default),
            max_window_minutes=cfg.get("max_window_minutes", pv.MAX_WINDOW_MINUTES.default),
            end_segment_minutes=cfg.get("end_segment_minutes", pv.END_SEGMENT_MINUTES.default),
            strong_plateau_drop_a=cfg.get("strong_plateau_drop_a", pv.STRONG_DROP_A.default),
            weak_plateau_drop_a=cfg.get("weak_plateau_drop_a", pv.WEAK_DROP_A.default),
        )
        observer = getattr(host, "_recovery_plateau_observer", None)
        if observer is not None and observer.recipe != recipe:
            observer.reset()
            observer = None
        if observer is None:
            observer = RecoveryPlateauObserver(recipe=recipe)
            host._recovery_plateau_observer = observer
        intent = str(getattr(getattr(host, "_v2_intent", None), "value", getattr(host, "_v2_intent", ""))).lower()
        eligible = (
            stage_before == host.STAGE_MAIN
            and host.battery_type == host.PROFILE_EFB
            and intent in {"recovery", "conditioning"}
            and normalize_output_on(output_is_on) is True
        )
        plateau = observer.observe(
            session_id=str(host._v2_trace_session_id or ""),
            timestamp_s=float(timestamp_s),
            voltage_v=float(voltage),
            current_a=float(current),
            target_voltage_v=float(target_before) if target_before is not None else math.nan,
            is_cv=bool(is_cv),
            temp_valid=temp_ext is not None and math.isfinite(finite_or_nan(temp_ext)),
            eligible=eligible,
        )
        host._recovery_plateau_latest = plateau
        actions["efb_recovery_plateau_shadow"] = {
            "verdict": plateau.verdict.value,
            "elapsed_minutes": round(plateau.elapsed_minutes, 1),
            "current_drop_a": plateau.current_drop_a,
            "reason": plateau.reason,
            "actuator_authority": False,
        }
    except Exception:
        host._recovery_plateau_latest = None
        logger.exception("EFB recovery plateau shadow observation failed")
        actions["efb_recovery_plateau_shadow"] = {
            "verdict": "invalid",
            "reason": "observer_error",
            "actuator_authority": False,
        }


async def _run_charge_session_tick_body(
    host: Any,
    voltage: float,
    current: float,
    temp_ext: Optional[float],
    is_cv: bool,
    ah: float,
    output_is_on: Optional[Any] = None,
    manual_off_active: bool = False,
    is_cc: Optional[bool] = None,
    manual_active: bool = False,
    native_live: Optional[Dict[str, Any]] = None,
    main_sample_transition: bool = False,
) -> Dict[str, Any]:
    """Execute the shared non-Cooling automatic session orchestration."""
    # A P11 permit is strictly tick-local. An old review read or an earlier
    # matching Native sample must never authorize a later diagnostic action.
    host._p11_reviewed_source_permit = None
    stage_before = host.current_stage
    mix_authority = getattr(host, "_mix_active_authority", None)
    mix_session_id: Optional[str] = None
    if stage_before == host.STAGE_MIX and mix_authority is not None:
        mix_session_id = mix_authority_session_id(host)
        # Unknown Output cannot prove an inactive HV interval. Conservatively
        # charge it as active; runtime telemetry safety independently fails closed.
        output_state = normalize_output_on(output_is_on)
        mix_authority.observe(mix_session_id, active=(output_state is not False))

    await refresh_pre_tick_diagnostics(host)
    target_before = host._v2_target_voltage_v
    if target_before is None and stage_before not in {
        host.STAGE_IDLE, host.STAGE_SAFE_WAIT, host.STAGE_COOLING,
    }:
        try:
            target_before = float(host._get_target_v_i(temp_ext)[0])
        except Exception:
            target_before = None

    # Persistent Manual-OFF is an asynchronous terminal kill condition owned
    # outside AUTO chemistry. It cannot perturb automatic decisions in this tick.
    # Native recipes keep the original production stage owner and host state.
    # Manual/Custom and sessions without a recognized AUTO intent remain on
    # the preexisting route. This is not the user recipe SET/OFF runner.
    from runtime.charge.programs.native_recipe_runtime import (
        native_recipe_id_for_host, run_native_recipe_tick,
    )
    native_recipe_id = native_recipe_id_for_host(host)
    stage_inputs = dict(
        stage_before=stage_before,
        voltage=voltage,
        current=current,
        temp_ext=temp_ext,
        is_cv=is_cv,
        ah=ah,
        output_is_on=output_is_on,
        manual_off_active=False,
        is_cc=is_cc,
        manual_active=manual_active,
    )
    if native_recipe_id is None:
        actions = await run_charge_stage_tick(host, **stage_inputs)
    else:
        actions = await run_native_recipe_tick(
            native_recipe_id, host, **stage_inputs,
        )

    timestamp_s = host.last_update_time or time.time()
    resolved_is_cc = bool(is_cc) if is_cc is not None else not bool(is_cv)
    authority_decision = None
    first_stage: Optional[FirstStageAssessment] = None
    main_native = None
    main_cv_eligible = None
    recovery_exposure = None
    try:
        if native_live is not None and stage_before == host.STAGE_DESULFATION:
            from runtime.telemetry.accumulator import recovery_exposure_sample
            recovery_exposure = recovery_exposure_sample(
                native_live, segment=(host._v2_trace_session_id, host._v2_trace_started_at,
                                      host.antisulfate_count, host.stage_start_time),
                now_monotonic=time.monotonic(),
                interrupted=main_sample_transition or host.current_stage != stage_before
                or any(key in actions for key in ("turn_off", "turn_on", "emergency_stop", "set_voltage", "set_current")),
            )
            pending_p11 = getattr(host, "_p11_diagnostic_pause_request", None)
            if pending_p11 is not None and recovery_exposure.get("valid") is True:
                from application.p11_review_source import bind_p11_current_review
                host._p11_reviewed_source_permit = await bind_p11_current_review(
                    pending_p11,
                    binding=getattr(host, "_service_review_binding", None),
                    selected_native=getattr(host, "_native_recipe_session_selection", None),
                )
        if native_live is not None and stage_before == host.STAGE_MAIN:
            from runtime.charge.evidence.first_stage import qualify_main_native
            host._main_native_cursor, main_native = qualify_main_native(
                native_live, previous=getattr(host, "_main_native_cursor", None),
                segment=(host._v2_trace_session_id, host._v2_trace_started_at,
                         host.stage_start_time, host._agm_stage_idx),
                now_monotonic=time.monotonic(), target_v=target_before,
                voltage=voltage, current=current, temperature=temp_ext,
                is_cv=bool(is_cv), is_cc=resolved_is_cc,
                transition=main_sample_transition or normalize_output_on(output_is_on) is not True or any(
                    key in actions for key in ("set_voltage", "set_current", "turn_on", "turn_off", "emergency_stop")
                ) or host.current_stage != stage_before,
            )
            main_cv_eligible = main_native["eligible"]
        elif native_live is not None:
            host._main_native_cursor = None
        runtime = host._v2_runtime
        if runtime is None:
            runtime = host._new_runtime(
                started_at=host._v2_trace_started_at or host.total_start_time or timestamp_s
            )
        analyzer = getattr(getattr(runtime, "tracker", None), "_analyzer", None)
        prior_current_min = (
            getattr(analyzer, "_current_min_a", None) if analyzer is not None else None
        )
        if analyzer is not None:
            stage_limit = getattr(host, "_phase_current_limit", None)
            analyzer.current_limit_a = (
                float(stage_limit)
                if stage_before == host.STAGE_MIX
                and isinstance(stage_limit, (int, float))
                and not isinstance(stage_limit, bool)
                and math.isfinite(stage_limit)
                and stage_limit > 0
                else None
            )
        record = runtime.observe(
            RecoveryTracePoint(
                timestamp_s=timestamp_s,
                stage=stage_before,
                voltage_v=finite_or_nan(voltage),
                current_a=finite_or_nan(current),
                temp_c=finite_or_nan(temp_ext),
                is_cv=bool(is_cv),
                is_cc=resolved_is_cc,
                target_voltage_v=target_before,
                ah=finite_or_nan(ah),
                main_cv_eligible=main_cv_eligible,
            ),
            legacy_actions=actions,
            output_is_on=normalize_output_on(output_is_on),
        )

        log_analysis_events(
            record,
            stage=stage_before,
            session_id=host._v2_trace_session_id,
            timestamp_s=timestamp_s,
        )
        # The authoritative analyzer already accepted the new Imin/Vmax.
        # Persist the operator milestone through the existing log_event_sub
        # action, without creating another timer or changing stage decisions.
        if (normalize_output_on(output_is_on) is True
                and is_authoritative_charge_stage(host, stage_before)):
            milestone = operator_journal_signal_event(
                record,
                stage=stage_before,
                main_stage=host.STAGE_MAIN,
                mix_stage=host.STAGE_MIX,
                previous_current_min_a=prior_current_min,
                is_cv=bool(is_cv),
                is_cc=(is_cc is True),
            )
            if milestone:
                actions.setdefault("log_event_sub", milestone)
        metrics = record.analysis.metrics
        analyzer = getattr(getattr(runtime, "tracker", None), "_analyzer", None)
        mode = "CV" if bool(is_cv) else ("CC" if bool(resolved_is_cc) else None)
        host._v2_session_signal_context = build_signal_context(SignalContextInput(
            stage=stage_before,
            mode=mode,
            session_id=host._v2_trace_session_id,
            session_generation=float(host._v2_trace_started_at or 0.0),
            output_is_on=output_is_on,
            is_cv=bool(is_cv),
            is_cc=bool(resolved_is_cc),
            telemetry_valid=not record.analysis.has(SignalEvent.TELEMETRY_INVALID),
            timestamp_s=float(timestamp_s),
            now_s=time.time(),
            target_voltage_v=target_before,
            metrics=metrics,
            analyzer=analyzer,
        ))

        sample = MainSampleEvidenceInput(
            stage=stage_before,
            main_stage=host.STAGE_MAIN,
            target_voltage_v=target_before,
            timestamp_s=float(timestamp_s),
            voltage_v=float(voltage),
            current_a=float(current),
            is_cv=bool(is_cv),
            chemistry=chemistry_for_profile(host.battery_type),
            capacity_ah=float(host.ah_capacity),
            plateau_required_minutes=(
                float(AGM_PLATEAU_REQUIRED_MINUTES.default)
                if host.battery_type == host.PROFILE_AGM
                else float(STANDARD_PLATEAU_REQUIRED_MINUTES.default)
            ),
            plateau_window_minutes=float(PLATEAU_EVIDENCE_WINDOW_MINUTES.default),
            events=frozenset(record.analysis.events),
            dtemp_c_per_min=metrics.d_temp_c_per_min,
            dcurrent_a_per_min=metrics.d_current_a_per_min,
            dvoltage_v_per_min=metrics.d_voltage_v_per_min,
            temperature_c=getattr(getattr(record.analysis, "sample", None), "temp_c", None),
        )
        first_stage_evidence = host._main_sample_evidence.assess(sample)
        if main_cv_eligible is False:
            # Preserve actual unsafe/invalid assessments, but suppress positive
            # tail and plateau evidence from clipped or transitional samples.
            host._main_sample_evidence.reset()
            if (first_stage_evidence.assessment is not None
                    and first_stage_evidence.assessment.state in {
                        FirstStageState.TAIL_READY, FirstStageState.STUCK_PLATEAU,
                    }):
                first_stage_evidence = type(first_stage_evidence)(None, None)
        first_stage = apply_continuous_tail_hold(
            host,
            first_stage_evidence.assessment,
            stage_before=stage_before,
            timestamp_s=float(timestamp_s),
        )

        from runtime.charge.evidence.analytical_conclusion import project_analytical_conclusion
        host._analytical_conclusion = project_analytical_conclusion(
            record, session_id=host._v2_trace_session_id,
            battery_id=host._v2_battery_id, output_on=normalize_output_on(output_is_on),
            history=getattr(getattr(runtime, "tracker", None), "evidence", None),
            diagnostics=getattr(host, "_diagnostic_assessment", None),
            native_fresh=(recovery_exposure.get("native_fresh") if recovery_exposure is not None
                          else main_native.get("native_fresh") if main_native is not None else None),
            # MAIN eligibility is the existing qualified CV window, not a
            # general claim that functional observations are comparable.
            comparable_window=None,
        )
        _observe_efb_recovery_plateau_shadow(
            host, stage_before=stage_before, timestamp_s=timestamp_s,
            voltage=voltage, current=current, temp_ext=temp_ext,
            target_before=target_before, is_cv=is_cv and main_cv_eligible is not False,
            output_is_on=output_is_on, actions=actions,
        )
        if (stage_before == host.STAGE_DESULFATION
                and getattr(host,"_service_review_binding",None) is not None):
            # Current append-only review + existing budget journal: advisory
            # only; never grant a numerical Native action or extra exposure.
            from application.desulf_persisted_review_source import inspect_current_desulf_review
            persisted_science = await inspect_current_desulf_review(host)
            if persisted_science is not None:
                actions["desulf_persisted_review"] = persisted_science
        mix_objective=None
        if (stage_before == host.STAGE_MAIN
                and getattr(host,"battery_type",None) in {"Ca/Ca","EFB"}):
            # The existing current service review is the only MIX purpose
            # producer; an invalid/obsolete review supplies no objective.
            from application.mix_objective_binding import read_bound_mix_objective
            mix_objective=await read_bound_mix_objective(host)
        if is_authoritative_charge_stage(host, stage_before):
            temp_value = math.nan if temp_ext is None else finite_or_nan(temp_ext)
            if math.isfinite(temp_value):
                authority_decision = apply_charge_stage_authority(
                    host,
                    record=record,
                    first_stage=first_stage,
                    stage_before=stage_before,
                    timestamp_s=timestamp_s,
                    voltage=float(voltage),
                    current=float(current),
                    temp=temp_value,
                    ah=float(ah),
                    is_cv=bool(is_cv),
                    is_cc=resolved_is_cc,
                    actions=actions,
                    output_is_on=output_is_on, recovery_exposure=recovery_exposure,
                    mix_objective=mix_objective,
                )
        else:
            host._trace_lifecycle.observe_disagreement(record, stage=stage_before)

        if host._analytical_conclusion is not None:
            from runtime.charge.evidence.analytical_conclusion import with_diagnostic_report
            host._analytical_conclusion = with_diagnostic_report(
                host._analytical_conclusion,getattr(host,"_diagnostic_assessment",None))
        from application.relaxation_observation import attach_rest_observation
        attach_rest_observation(host,native_live,now_monotonic=time.monotonic(),
            eligible=stage_before==host.STAGE_SAFE_WAIT,
            interrupted=main_sample_transition or host.current_stage!=stage_before
            or any(key in actions for key in ("turn_on","turn_off","emergency_stop","set_voltage","set_current")))
        trace_point = build_trace_point_metadata(TracePointInput(
            timestamp_s=timestamp_s,
            stage_before=stage_before,
            stage_after=host.current_stage,
            target_before=target_before,
            voltage=voltage,
            current=current,
            temp_ext=temp_ext,
            is_cv=is_cv,
            is_cc=resolved_is_cc,
            ah=ah,
            output_is_on=output_is_on,
        ))
        if stage_before == host.STAGE_DESULFATION and isinstance(actions.get("desulf_persisted_review"), dict):
            trace_point["desulf_persisted_review"] = actions["desulf_persisted_review"]
        if stage_before == host.STAGE_DESULFATION and isinstance(actions.get("desulf_scientific_candidate"), dict):
            trace_point["desulf_scientific_candidate"] = actions["desulf_scientific_candidate"]
        if stage_before == host.STAGE_DESULFATION and isinstance(actions.get("desulf_workpoint"), dict):
            # This is a *proposal* at observation time, never proof that a
            # physical setter completed. The ExecutionPort owns its ACK.
            trace_point["desulf_workpoint"] = actions["desulf_workpoint"]
        if stage_before == host.STAGE_DESULFATION and isinstance(actions.get("desulf_response"), dict):
            # The same already-accepted stage decision is visible in the
            # existing trace; this is not an extra journal or observer.
            trace_point["desulf_response"] = actions["desulf_response"]
        if stage_before == host.STAGE_DESULFATION:
            # D12.10 scientific next-step advice uses the same accepted
            # stage action/response and never authorizes or schedules output.
            from runtime.charge.evidence.desulf_next_action import assess_desulf_next_step
            trace_point["desulf_next_step"] = assess_desulf_next_step(
                actions, transitioned_to_safe_wait=(
                    host.current_stage == host.STAGE_SAFE_WAIT)).metadata()
        if recovery_exposure is not None:
            # The authority can append a transition after capture.
            if host.current_stage != stage_before or any(
                key in actions for key in ("turn_off", "turn_on", "emergency_stop", "set_voltage", "set_current")
            ):
                recovery_exposure["interrupted"] = True
            trace_point["recovery_exposure"] = recovery_exposure
        if main_native is not None:
            trace_point["main_cv_eligible"] = main_cv_eligible
            trace_point["main_native"] = main_native
        if stage_before == host.STAGE_MAIN:
            # Optional analytical projection: broken/removed reporting code
            # must not change existing MAIN/Safety actions or request OFF.
            try:
                from application.main_endpoint_projection import project_main_endpoint
                trace_point["main_endpoint"] = project_main_endpoint(
                    host, native=main_native, first_stage=first_stage,
                    decision=authority_decision, is_cv=bool(is_cv), is_cc=resolved_is_cc,
                    timestamp_s=timestamp_s,
                )
                from application.main_manufacturer_finish_source import inspect_main_manufacturer_finish
                trace_point["main_endpoint"]["model_finish"] = await inspect_main_manufacturer_finish(
                    host,electrical_profile_complete=(
                        trace_point["main_endpoint"].get("electrical_profile_complete") is True))
                # Keep the existing UI support snapshot aligned with the same
                # endpoint trace; never introduce a second display cache.
                host._main_endpoint_latest = trace_point["main_endpoint"]
                if (isinstance(actions.get("service_followup"), dict)
                        and trace_point["main_endpoint"].get("electrical_profile_complete") is True):
                    # Enrich the original completion receipt; do not replace
                    # the original terminal OFF or its persisted reason.
                    actions["service_followup"]["model_finish_review"] = (
                        trace_point["main_endpoint"]["model_finish"])
                    if trace_point["main_endpoint"]["model_finish"].get(
                            "status") == "REVIEWED_MAIN_ONLY_ENDPOINT_OFF_PENDING":
                        # Only an exact current manufacturer review may
                        # replace the generic unknown-method HMI label.
                        actions["service_followup"]["manufacturer_finish"] = (
                            "REVIEWED_MAIN_ONLY_ENDPOINT_OFF_PENDING")
            except Exception:
                logger.exception("MAIN endpoint display analysis unavailable")
                host._main_endpoint_latest = None
                trace_point["main_endpoint"] = {
                    "status": "unknown", "reason": "endpoint_module_unavailable",
                    "electrical_profile_complete": False,
                    "functional_status": "UNKNOWN", "soc": "UNKNOWN",
                }
        else:
            host._main_endpoint_latest = None
        from runtime.charge.evidence.analytical_conclusion import conclusion_metadata
        trace_point["analytical_conclusion"] = conclusion_metadata(host._analytical_conclusion)
        actions["recovery_shadow"] = build_shadow_metadata(
            record,
            trace_point=trace_point,
            first_stage=first_stage,
            authority_decision=authority_decision,
        )
    except Exception as exc:
        logger.exception("Recovery observation/authority failed")
        from application.relaxation_observation import invalidate_rest_observation
        invalidate_rest_observation(host)
        host._analytical_conclusion = None
        host._v2_session_signal_context = None
        host._main_endpoint_latest = None
        trace_point = build_trace_point_metadata(TracePointInput(
            timestamp_s=timestamp_s,
            stage_before=stage_before,
            stage_after=host.current_stage,
            target_before=target_before,
            voltage=voltage,
            current=current,
            temp_ext=temp_ext,
            is_cv=is_cv,
            is_cc=resolved_is_cc,
            ah=ah,
            output_is_on=output_is_on,
        ))
        if native_live is not None and stage_before == host.STAGE_DESULFATION:
            trace_point["recovery_exposure"] = {"valid": False, "interrupted": True}
        if native_live is not None and stage_before == host.STAGE_MAIN:
            trace_point["main_cv_eligible"] = False
            trace_point["main_native"] = main_native
            host._main_native_cursor = None
        actions["recovery_shadow"] = {
            "status": "error",
            "decision": None,
            "reason": "V2 observation/authority failed",
            "error_type": type(exc).__name__,
            "authority": "modular",
            "trace_point": trace_point,
        }
        if is_authoritative_charge_stage(host, stage_before) and host.current_stage == stage_before:
            temp_value = finite_or_nan(temp_ext)
            if math.isfinite(temp_value):
                apply_stop_and_diagnose(
                    host,
                    actions=actions,
                    now=timestamp_s,
                    voltage=finite_or_nan(voltage),
                    current=finite_or_nan(current),
                    temp=temp_value,
                    ah=finite_or_nan(ah),
                    reason=f"v2_internal_error:{type(exc).__name__}",
                )
            else:
                actions["emergency_stop"] = True
                actions["turn_off"] = True

    try:
        if await host._trace_lifecycle.capture_if_ready(
            build_recovery_trace_context(host), actions["recovery_shadow"],
            idle_stage=host.STAGE_IDLE,
        ):
            actions["recovery_shadow"]["persistence"] = "stored"
    except Exception as exc:
        logger.exception("RECOVERY_TRACE persistence failed; actuator decision remains valid")
        actions["recovery_shadow"]["persistence"] = "error"
        actions["recovery_shadow"]["persistence_error_type"] = type(exc).__name__

    next_target = actions.get("set_voltage")
    if next_target is not None:
        host._v2_target_voltage_v = finite_or_nan(next_target)
    elif host.current_stage != stage_before:
        try:
            host._v2_target_voltage_v = float(host._get_target_v_i(temp_ext)[0])
        except Exception:
            host._v2_target_voltage_v = None
    host._v2_last_stage = host.current_stage

    transition_reason = str(authority_decision.reason or "") if authority_decision is not None else ""
    if not transition_reason:
        transition_reason = str(actions.get("log_event") or actions.get("log_event_end") or "")
    host._log_stage_transition(
        old_stage=stage_before,
        new_stage=host.current_stage,
        timestamp_s=timestamp_s,
        reason=transition_reason,
    )
    if host.current_stage not in {host.STAGE_IDLE, host.STAGE_DONE}:
        host._save_session(float(voltage), float(current), float(ah))

    if mix_session_id is not None and host.current_stage != host.STAGE_MIX:
        try:
            mix_authority.set_inactive(mix_session_id)
        except MixActiveAuthorityError:
            pass
    elif (
        mix_authority is not None
        and stage_before != host.STAGE_MIX
        and host.current_stage == host.STAGE_MIX
    ):
        # A transition keeps/turns Output ON. Start now; conservative slight
        # over-count is preferable to extending automatic high-voltage authority.
        mix_session_id = mix_authority_session_id(host)
        try:
            mix_authority.observe(mix_session_id, active=True)
        except MixActiveAuthorityError:
            mix_authority.begin(mix_session_id, active=True)
    return actions


__all__ = ["run_charge_session_tick"]
