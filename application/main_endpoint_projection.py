"""P3 read-only MAIN endpoint projection into the existing runtime host.

No new sample source, clock, stage decision, task, persistence or actuator.
Analytical exceptions cannot fail a safety/STOP or ordinary MAIN execution.
"""
from __future__ import annotations

import logging
from typing import Any, Mapping

from runtime.charge.evidence.main_endpoint_assessment import assess_main_endpoint

logger = logging.getLogger(__name__)


def project_main_endpoint(host: Any, *, native: Mapping[str, Any] | None,
                          first_stage: Any, decision: Any,
                          is_cv: bool, is_cc: bool) -> dict[str, Any]:
    try:
        result = assess_main_endpoint(
            native=native, first_stage=first_stage, decision=decision,
            is_cv=bool(is_cv), is_cc=bool(is_cc))
        summary = result.metadata()
        from runtime.charge.evidence.main_finish_followup import assess_main_finish_followup
        summary["service_followup"] = assess_main_finish_followup(result.status).metadata()
        host._main_endpoint_latest = summary
        return summary
    except Exception:
        logger.exception("MAIN endpoint analytical projection unavailable")
        host._main_endpoint_latest = None
        return {
            "status": "unknown",
            "reason": "endpoint_analysis_unavailable",
            "regulation": "UNKNOWN",
            "free_cv_confirmed": False,
            "electrical_profile_complete": False,
            "functional_status": "UNKNOWN",
            "soc": "UNKNOWN",
            "service_followup": {
                "next_step": "RECHECK_TELEMETRY",
                "electrical_profile_complete": False,
                "functional_assessment": "UNKNOWN",
                "manufacturer_finish": "NOT_EVALUATED",
                "reason": "endpoint_analysis_unavailable",
            },
        }
