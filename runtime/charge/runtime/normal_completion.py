"""Terminal completion for NORMAL charge: no MIX, recovery or storage."""
from __future__ import annotations

import logging

from runtime.charge.terminal_intent import (
    DONE_COMPLETION_TERMINAL, DONE_OUTPUT_OFF, TerminalPersistenceRequest,
)

logger = logging.getLogger("rd6018.charge.normal")


def complete_normal_charge(host, *, actions, now, voltage, current, temp, ah, reason):
    """Record normal completion and request verified OFF through existing executor."""
    from runtime.charge.evidence.service_assessment import (
        ServiceOutcome, TerminationReason, describe_outcome,
    )
    from runtime.charge.evidence.main_endpoint_assessment import MainEndpointStatus
    from runtime.charge.evidence.main_finish_followup import assess_main_finish_followup
    followup = assess_main_finish_followup(MainEndpointStatus.PROFILE_COMPLETE)
    previous_stage = host.current_stage
    elapsed = max(0.0, now - host.stage_start_time)
    stage_ah = max(0.0, ah - host._stage_start_ah)
    host._recovery_safe_wait = None
    host._final_safe_wait = None
    host.current_stage = host.STAGE_DONE
    host._clear_restored_targets()
    host.stage_start_time = now
    host._stage_start_ah = ah
    host.finish_timer_start = None
    host._main_sample_evidence.reset()
    actions.update({
        "turn_off": True,
        # Terminal document is OFF intent, not independent R18 proof.
        # The existing ExecutionPort must produce a positive post-OFF
        # Native witness before application announces verified shutdown.
        "normal_completion_off_proof_required": True,
        "notify": "\u042d\u043b\u0435\u043a\u0442\u0440\u0438\u0447\u0435\u0441\u043a\u0438\u0439 MAIN endpoint \u0434\u043e\u0441\u0442\u0438\u0433\u043d\u0443\u0442. Output OFF \u0437\u0430\u043f\u0440\u043e\u0448\u0435\u043d; \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d\u0438\u0435 Native R18 \u043e\u0436\u0438\u0434\u0430\u0435\u0442\u0441\u044f.",
        "log_event": "NORMAL_MAIN_ENDPOINT_OFF_REQUESTED",
        "log_event_sub": (
            describe_outcome(ServiceOutcome(TerminationReason.PROFILE_COMPLETE))
            + " | service_next=" + followup.next_step.value
            + " | manufacturer_finish=" + followup.manufacturer_finish
        ),
        "service_followup": followup.metadata(),
        "log_event_end": {
            "stage": previous_stage, "v": voltage, "i": current,
            "t": temp, "ah": ah, "time_sec": elapsed,
            "ah_on_stage": stage_ah, "trigger": reason,
        },
    })
    host._save_session(
        voltage, current, ah,
        terminal_request=TerminalPersistenceRequest(
            DONE_COMPLETION_TERMINAL, DONE_OUTPUT_OFF, voltage, current, ah,
        ),
    )
    logger.info("Normal charge complete: %s -> Done | %s", previous_stage, reason)
