"""Attach observation-only relaxation to the existing shared conclusion."""
from dataclasses import replace
import logging
from runtime.charge.evidence.relaxation import observe_relaxation

logger = logging.getLogger(__name__)


def invalidate_rest_observation(host):
    cursor=getattr(host,"_relaxation_cursor",None)
    if cursor is not None:
        host._relaxation_cursor=replace(cursor,uninterrupted=False)


def attach_rest_observation(host, live, *, now_monotonic, eligible, interrupted=False,
                            after_monotonic=None):
    conclusion=getattr(host,"_analytical_conclusion",None)
    if not eligible or conclusion is None:
        invalidate_rest_observation(host)
        return
    try:
        cursor,result=observe_relaxation(
            getattr(host,"_relaxation_cursor",None),live,
            identity=(conclusion.session_id,conclusion.battery_id,conclusion.source,
                      conclusion.observation.stage),
            now_monotonic=now_monotonic,interrupted=interrupted,
            after_monotonic=after_monotonic)
        host._relaxation_cursor=cursor
        host._analytical_conclusion=replace(conclusion,relaxation=result)
    except Exception:
        invalidate_rest_observation(host)
        logger.exception("Rest observation unavailable")
