"""Read-only adapters for existing observation owners, never a poller."""
from __future__ import annotations
from dataclasses import dataclass
import logging
import time

from rd6018_telemetry import as_bool, finite_float, resolve_regulation, RegulationMode
from recovery_session import RecoveryTracePoint
from runtime.charge.evidence.analytical_conclusion import project_observation
from runtime.telemetry.accumulator import recovery_exposure_sample

logger = logging.getLogger(__name__)


def _number(value):
    number=finite_float(value)
    return number if number is not None else float("nan")


def _point(live, *, timestamp_s, stage):
    mode=resolve_regulation(live)
    return RecoveryTracePoint(timestamp_s=timestamp_s,stage=stage,
        voltage_v=_number(live.get("battery_voltage")),current_a=_number(live.get("current")),
        temp_c=_number(live.get("temp_ext")),is_cv=mode is RegulationMode.CV,
        is_cc=mode is RegulationMode.CC,
        target_voltage_v=finite_float(live.get("set_voltage_readback_v2")),
        ah=finite_float(live.get("ah")))


def publish_manual_observation(session, live):
    """Manual already owns operator stop/Delta calculations. Do not repeat them."""
    session._analytical_conclusion=None
    try:
        identity=getattr(session,"session_identity",None)
        session_id=getattr(identity,"session_id",None)
        point=_point(live,timestamp_s=time.time(),stage="manual:"+session.request.operation_mode)
        report=recovery_exposure_sample(live,segment=(session_id,point.stage),
                                       now_monotonic=time.monotonic())
        session._analytical_conclusion=project_observation(
            point,session_id=session_id,output_on=as_bool(live.get("switch")),
            native_fresh=report["native_fresh"],source="manual",
            extra_limitations=("manual_operator_delta_not_canonical_signal_analysis",))
        from application.relaxation_observation import attach_rest_observation
        attach_rest_observation(session,live,now_monotonic=time.monotonic(),
                                eligible=as_bool(live.get("switch")) is False)
    except Exception:
        logger.exception("Manual analytical projection unavailable")


@dataclass(frozen=True)
class RecipeObservationCursor:
    segment: tuple
    stamps: tuple
    last_seen: float


def publish_recipe_observation(host, binding, live, *, now_s, now_monotonic,
                               interrupted=False):
    """Use the existing session tracker, only for fresh coherent ON samples.

    Step boundaries, output transitions, setpoint changes, callback replay
    and gaps invalidate continuity. No chemistry stage is inferred from a
    user SET/OFF step. The projection is advisory, not a recipe condition.
    """
    host._analytical_conclusion=None
    try:
        session=binding.session
        step=session.state.step
        index=step.step_index if step is not None else None
        identity=session.identity.session_id
        stage=f"step:{session.recipe.recipe_id}:{session.recipe.version}:{index}"
        live=live or {}
        point=_point(live,timestamp_s=now_s,stage=stage)
        report=recovery_exposure_sample(live,segment=(identity,stage),
                    now_monotonic=now_monotonic,interrupted=interrupted)
        output=as_bool(live.get("switch"))
        signals=None
        history=None
        reasons=[]
        previous=getattr(host,"_recipe_analysis_cursor",None)
        runtime=getattr(host,"_v2_runtime",None)
        tracker=getattr(runtime,"tracker",None)
        if (report["valid"] and output is True and not interrupted and step is not None
                and session.state.pending is None and not session.state.completed
                and index<len(session.recipe.steps)
                and session.recipe.steps[index]["action"]=="set"
                and point.voltage_v>0):
            fields=report["fields"]
            stamps=tuple(fields[k]["stamp"] for k in sorted(fields))
            segment=(identity,stage,report["process_epoch"],fields["current"]["generation"],
                     fields["set_voltage_readback_v2"]["value"],
                     fields["set_current_readback_v2"]["value"],fields["regulation_code"]["value"])
            if tracker is None and callable(getattr(host,"_new_runtime",None)):
                runtime=host._new_runtime(started_at=getattr(host,"_v2_trace_started_at",None) or now_s)
                tracker=runtime.tracker
            barrier=getattr(host,"_recipe_analysis_after_monotonic",None)
            if barrier is not None and min(stamps)<=barrier:
                reasons.append("recipe_callbacks_precede_execution_boundary")
                if tracker is not None:
                    tracker.break_observation_window()
                tracker=None
            if tracker is not None:
                limit=tracker._analyzer.config.main_imin_max_gap_s
                same=previous is not None and previous.segment==segment
                same_source=(previous is not None and
                             (previous.segment[0],*previous.segment[2:4])==(segment[0],*segment[2:4]))
                replay=same_source and any(a<=b for a,b in zip(stamps,previous.stamps))
                if replay:
                    tracker.break_observation_window()
                    reasons.append("recipe_callbacks_not_new")
                    # Retain the high-water mark. Repeated callbacks cannot
                    # seed a new positive observation after invalidation.
                    host._recipe_analysis_cursor=previous
                else:
                    if (not same or not 0<now_s-previous.last_seen<=limit or
                            max(a-b for a,b in zip(stamps,previous.stamps))>limit):
                        tracker.break_observation_window()
                    signals=tracker.observe(point)
                    history=tracker.evidence
                    host._recipe_analysis_cursor=RecipeObservationCursor(segment,stamps,now_s)
        else:
            reasons.append("recipe_energized_window_unqualified")
            if tracker is not None:
                tracker.break_observation_window()
            # Keep prior callback watermark through invalid/OFF observations.
        host._analytical_conclusion=project_observation(
            point,signals=signals,session_id=identity,battery_id=getattr(host,"_v2_battery_id",None),
            output_on=output,history=history,native_fresh=report["native_fresh"],
            source="step_recipe",extra_limitations=tuple(reasons))
        from application.relaxation_observation import attach_rest_observation
        attach_rest_observation(host,live,now_monotonic=now_monotonic,
            eligible=(step is not None and session.state.pending is None and not session.state.completed
                      and index<len(session.recipe.steps) and session.recipe.steps[index]["action"] in {"off","wait"}),
            interrupted=interrupted,after_monotonic=getattr(host,"_recipe_analysis_after_monotonic",None))
    except Exception:
        logger.exception("Recipe analytical projection unavailable")
        host._analytical_conclusion=None


def invalidate_recipe_observation(host, *, after_monotonic=None):
    """An execution receipt or skipped tick ends the observed segment."""
    host._analytical_conclusion=None
    from application.relaxation_observation import invalidate_rest_observation
    invalidate_rest_observation(host)
    if after_monotonic is not None:
        host._recipe_analysis_after_monotonic=after_monotonic
    tracker=getattr(getattr(host,"_v2_runtime",None),"tracker",None)
    if tracker is not None:
        tracker.break_observation_window()


def attach_manual_delta_result(session, result):
    """Reuse the exact operator-condition result; never recompute extrema."""
    from dataclasses import replace
    from runtime.charge.evidence.analytical_conclusion import AnalyticalConclusion
    conclusion=getattr(session,"_analytical_conclusion",None)
    if isinstance(conclusion,AnalyticalConclusion) and conclusion.source=="manual":
        session._analytical_conclusion=replace(conclusion,operator_delta=result)
