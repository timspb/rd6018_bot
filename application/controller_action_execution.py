"""Application use case for executing one controller action batch.

The controller proposes data-only actions. The existing ExecutionPort owns
physical ordering/readback; this use case coordinates only the verified stage
commit and its operator-facing effects.
"""

from __future__ import annotations

import time
from typing import Any, Callable, Mapping, Optional

from runtime.charge.controller_state import set_last_known_output_on


async def execute_controller_action_batch(
    actions: Mapping[str, Any],
    live: Mapping[str, Any],
    *,
    execution_port: Any,
    controller: Any,
    battery_v: float,
    current: float,
    temp: float,
    ah: float,
    max_stage_current_a: float,
    recipe_voltage_ceiling_v: float,
    notify: Callable[..., Any],
    log_event: Callable[..., Any],
    logger: Any,
    now: Callable[[], float] = time.time,
) -> Optional[bool]:
    """Run physical action batch, then commit only its verified transition."""
    # The same immutable Native review must still be admissible at the LAST
    # application boundary before dispatch. A numeric experimental plan cannot
    # exploit an already-restored session or a bypassed START review to energize.
    # Physical containment remains exclusively under the existing port.
    from application.native_budget_runtime_interlock import enforce_native_runtime_interlock
    await enforce_native_runtime_interlock(
        controller=controller, actions=actions, live=live,
        execution_port=execution_port,
    )
    # Auto recipe faults are STOPs, not ordinary fire-and-forget Output OFF.
    # The existing physical owner requests OFF BEFORE durable STOP/HALT. A
    # positive result requires fresh Native R18 and a committed fsynced fence.
    event=actions.get("log_event")
    if isinstance(event,str) and event.startswith("RECIPE_STOP |"):
        from application.recipe_automatic_stop import stop_existing_recipe
        witness=await stop_existing_recipe(
            actions=actions,controller=controller,execution_port=execution_port)
        log_event(controller.current_stage,battery_v,current,temp,ah,
                  "RECIPE_STOP_DURABLE_OFF_CONFIRMED | witness="+witness)
        notify("Recipe stopped, physical Output OFF confirmed and durable "
               "STOP recorded; no automatic recovery or replay.",critical=True)
        return None
    transition = actions.get("verified_enable_transition")
    guard = getattr(controller, "_main_current_guard", None)
    guarded_desulfation_return = False
    if (isinstance(transition, dict)
            and transition.get("kind") == "recovery_safe_wait_to_main"
            and guard is not None
            and callable(getattr(execution_port, "execute_desulfation_main_return", None))):
        guarded_desulfation_return = True
        execution = await execution_port.execute_desulfation_main_return(
            controller=controller, actions=actions, now=time.monotonic,
            max_stage_current_a=float(max_stage_current_a),
            recipe_voltage_ceiling_v=float(recipe_voltage_ceiling_v),
            battery_v=float(battery_v), current=float(current), ah=float(ah),
        )
        if execution is not None and not execution.verified:
            logger.warning("Guarded desulfation MAIN return denied: %s", execution.reason)
        enabled = bool(execution is not None and execution.verified)
        final_targets_missing = False
        final_verification_failed = bool(execution is not None and not execution.verified)
    else:
        execution = await execution_port.execute_controller_actions(
            actions,
            live,
            max_stage_current_a=float(max_stage_current_a),
            recipe_voltage_ceiling_v=float(recipe_voltage_ceiling_v),
        )
        enabled = execution.enabled
        final_targets_missing = execution.final_targets_missing
        final_verification_failed = execution.final_verification_failed

    if actions.get("model_main_finish_off_proof_required") is not None:
        # MAIN remains the same active charge session. Independent post-
        # command Native R18 OFF must precede the durable FINISH first SET.
        if not execution.normal_completion_off_confirmed:
            controller.stop(clear_session=False)
            raise RuntimeError("model MAIN to FINISH Native OFF not confirmed")
        try:
            from application.main_finish_continuation import (
                commit_verified_main_off_to_finish,
            )
            from battery_registry import latest_service_review
            plan=getattr(controller,"_model_finish_continuation",None)
            current_review=await latest_service_review(controller._v2_battery_id)
            if (plan is None or current_review is None
                    or current_review.current is not True
                    or current_review.identity != plan.battery
                    or current_review.intent.value != "normal"
                    or current_review.recipe_scope != "default"
                    or current_review.reviewed_at>plan.started_at_s
                    or current_review.evidence.manufacturer_finish_review
                        != plan.review):
                raise ValueError("model_finish_method_superseded_or_unreviewed")
            # The physical edge contract can change during hours of MAIN.
            # Recheck the enforced upper bound against current hardware,
            # never reuse an old managed lease or measured OFF response.
            from application.main_finish_continuation import (
                revalidate_existing_finish_physical_contract,
            )
            refreshed=await revalidate_existing_finish_physical_contract(
                execution_port,plan)
            if refreshed is None:
                raise ValueError("model_finish_physical_containment_stale")
            witness=execution.normal_completion_off_evidence_id
            binding=commit_verified_main_off_to_finish(
                controller,port=execution_port,
                main_off_witness=witness,observed_at_s=now(),
            )
        except Exception:
            # The physical Output is already OFF. Retire this half-transition
            # instead of running MAIN again without its FINISH binding.
            controller.stop(clear_session=False)
            logger.exception("Model FINISH binding after verified MAIN OFF failed")
            notify("Manufacturer FINISH handoff stopped after verified MAIN "
                   "Output OFF; no automatic retry or new Output ON.",
                   critical=True)
            return None
        log_event(controller.current_stage,battery_v,current,temp,ah,
                  "MAIN_TO_MODEL_FINISH_OFF_CONFIRMED | witness="+witness
                  +" | recipe="+binding.session.recipe.digest)
        notify("MAIN electrical endpoint and Native Output OFF verified; "
               "model FINISH is attached to the existing charge session. "
               "Its first SET remains guarded by fresh Native OFF and the "
               "independently reviewed physical envelope.",critical=False)
        return None

    if actions.get("normal_completion_off_proof_required") is not None:
        if not execution.normal_completion_off_confirmed:
            notify("NORMAL MAIN endpoint reached, but Output OFF has no fresh "
                   "Native R18 confirmation. Session quarantined; no auto-resume.",
                   critical=True)
            raise RuntimeError(
                "NORMAL MAIN endpoint reached; physical terminal OFF not confirmed")
        from application.service_charge_terminal_evidence import (
            project_verified_normal_terminal,
        )
        terminal=project_verified_normal_terminal(actions,execution)
        if terminal is None:
            raise RuntimeError("NORMAL terminal OFF source identity unavailable")
        witness=terminal.off_witness_reference
        # The original terminal document was saved BEFORE physical OFF.
        # Only the existing owner may now append a CAS-bound observation
        # receipt for a passive, unqualified postcharge voltage trace.
        # Failed optional provenance must never negate the verified hardware
        # OFF or create another session/actuation authority.
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation,
        )
        try:
            rest_observed = persist_normal_terminal_off_observation(
                controller, witness=witness, observed_at_s=now(),
            )
        except Exception:
            # Optional post-OFF observability must never turn a completed,
            # physically verified OFF into a failed terminal transition.
            logger.exception("NORMAL passive REST receipt unavailable")
            rest_observed = False
        if not rest_observed:
            logger.info("NORMAL post-OFF passive REST provenance not recorded")
        # Existing logger; not a new battery/session writer or a second
        # completion claim. ENDPOINT was persisted as OFF intent earlier.
        from math import isfinite
        observed=execution.normal_completion_off_observed_upper_s
        suffix=(f" | measured_off_response_upper_s={observed:.3f}"
                if type(observed) in (float,int)
                and isfinite(observed) and observed>=0 else "")
        log_event(controller.current_stage,battery_v,current,temp,ah,
                  "NORMAL_CHARGE_COMPLETE | TERMINAL_OFF_CONFIRMED | witness="+witness+suffix)
        from application.main_finish_terminal_guidance import (
            main_terminal_next_step,
        )
        notify(main_terminal_next_step(actions), critical=False)
        return None

    if actions.get("mix_final_off_proof_required") is not None:
        if not execution.mix_final_off_confirmed:
            notify("MIX completion entered SAFE_WAIT but final Output OFF "
                   "has no fresh Native R18 proof; quarantine active.",
                   critical=True)
            raise RuntimeError("MIX SAFE_WAIT OFF lacks fresh Native R18 proof")
        witness=execution.mix_final_off_evidence_id
        if (not isinstance(witness,str)
                or not witness.startswith("execution-port-off:")):
            raise RuntimeError("MIX SAFE_WAIT OFF identity unavailable")
        # Original physical MIX OFF was independently confirmed by the
        # single ExecutionPort, not by a D34 phase or an OFF-request ACK.
        # Only a SAME-session D34 active Native MIX cohort can consume it.
        if getattr(controller,"_research_mix_live_proof",None) is not None:
            from application.research_mix_existing_owner import (
                record_original_mix_verified_off,
            )
            if record_original_mix_verified_off(
                    controller,physical_off_witness=witness):
                try:
                    controller._save_session(
                        float(battery_v),float(current),float(ah))
                except BaseException:
                    controller._research_mix_completed=None
                    logger.exception(
                        "Original D34 MIX OFF was verified but its "
                        "single canonical session checkpoint failed")
        from math import isfinite
        observed=execution.mix_final_off_observed_upper_s
        suffix=(f" | measured_off_response_upper_s={observed:.3f}"
                if type(observed) in (float,int)
                and isfinite(observed) and observed>=0 else "")
        log_event(controller.current_stage,battery_v,current,temp,ah,
                  "MIX_FINAL_SAFE_WAIT_OFF_CONFIRMED | witness="+witness+suffix)
        notify("MIX phase ended; Output OFF independently verified via "
               "Native R18. Electrolyte mixing/equalization and usable "
               "battery function require separate measurements.",critical=False)
        return None

    if actions.get("p11_diagnostic_pause") is not None:
        if not execution.p11_off_confirmed:
            # The existing recovery guard is quarantined by ExecutionPort.
            # Never report a completed diagnostic OFF on command ACK alone.
            raise RuntimeError("DESULF P11 diagnostic OFF lacks fresh Native R18 proof")
        # Only the existing output owner can emit this *post-physical* witness.
        # The earlier stage STOP event says merely OFF requested. Preserve a
        # distinguishable positive result in the existing operator journal.
        witness = execution.p11_off_evidence_id
        if not isinstance(witness, str) or not witness.startswith("execution-port-off:"):
            raise RuntimeError("DESULF P11 OFF receipt identity unavailable")
        from math import isfinite
        observed_s=getattr(execution,"p11_off_observed_upper_s",None)
        observed_suffix=(
            f" | measured_off_response_upper_s={observed_s:.3f}"
            if type(observed_s) in (float,int)
            and isfinite(observed_s) and observed_s>=0.0 else ""
        )
        log_event(controller.current_stage, battery_v, current, temp, ah,
                  f"P11_DIAGNOSTIC_OFF_CONFIRMED | witness={witness}"
                  + observed_suffix)
        return None

    if actions.get("desulf_verified_current_reduction") is not None:
        if execution.desulf_current_verified:
            # The existing phase state is advanced only by the owner after
            # independent Native post-write acknowledgement. No new journal.
            controller._phase_current_limit = float(actions["set_current"])
            return None
        if execution.desulf_current_off_confirmed:
            controller.stop(clear_session=False)
            return False
        raise RuntimeError("DESULF P09 setter uncertain; physical OFF not confirmed")

    if actions.get("turn_on") and not enabled:
        logger.warning("Controller Output ON request was not verified; stage commit withheld")
    if final_targets_missing:
        logger.error("Final startup V/I verification lacks target")
    elif final_verification_failed:
        logger.error("Final V/I verification failed after startup settle; forcing OFF")

    if isinstance(transition, dict):
        commit = None
        if enabled:
            commit_fn = getattr(controller, "commit_verified_enable_transition", None)
            if callable(commit_fn):
                try:
                    commit = commit_fn(
                        transition,
                        now=now(),
                        voltage=float(battery_v),
                        current=float(current),
                        ah=float(ah),
                    )
                except Exception as exc:
                    # Physical ON may have completed before atomic session
                    # persistence rejected the transition. Contain immediately
                    # under the existing ExecutionPort; never leave energized
                    # hardware waiting for the orphan-output grace/watchdog.
                    logger.error(
                        "Verified Output ON lost its session commit: %s",
                        type(exc).__name__,
                    )
                    try:
                        off_verified = bool(await execution_port.request_emergency_off())
                    except Exception as off_exc:
                        logger.error(
                            "OFF containment after failed session commit raised: %s",
                            type(off_exc).__name__,
                        )
                        off_verified = False
                    if off_verified:
                        notify(
                            "🚨 Storage не закреплён в сессии. Output OFF подтверждён; "
                            "автоматическое продолжение заблокировано.",
                            critical=True,
                        )
                        return False
                    raise RuntimeError(
                        "verified enable session commit failed; Output OFF unconfirmed"
                    ) from exc
        if not enabled or not isinstance(commit, dict):
            # A failed recovery SAFE_WAIT -> MAIN enable must never replay
            # autonomously on the next charge tick. Retire that continuation
            # only after the existing execution owner positively proves OFF.
            if not enabled and transition.get("kind") == "recovery_safe_wait_to_main":
                off_proved = bool(await execution_port.request_emergency_off())
                if off_proved:
                    if guarded_desulfation_return:
                        logger.error("Guarded recovery MAIN return failed; durable SAFE_WAIT retained for retry")
                        return False
                    controller.stop(clear_session=True)
                    logger.error("Recovery SAFE_WAIT enable failed; verified OFF and retired session")
                    return False
                logger.error("Recovery SAFE_WAIT enable failed; OFF unconfirmed, retaining containment authority")
                return False
            if enabled:
                logger.error("Verified Output ON could not be bound to controller transition; forcing OFF")
                await execution_port.request_emergency_off()
                enabled = False
            logger.warning("Verified-enable stage transition remains pending in SAFE_WAIT")
        else:
            set_last_known_output_on(controller, True)
            event_name = str(commit.get("log_event") or "").strip()
            if event_name:
                log_event(controller.current_stage, battery_v, current, temp, ah, event_name)
            message = str(commit.get("notify") or "").strip()
            if message:
                notify(message, critical=False)
    return enabled


__all__ = ["execute_controller_action_batch"]
