"""D34 typed handoff from the existing D18 paired load-operation owner.

The paired owner is the existing ExecutionPort/D18/BW600/XH operation, not a
second executor. The D34 tick only consumes its independent qualified
observations and its actual terminal monitor. No alternate BW driver.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from runtime.discharge.offline_monitor import DischargeTick
from runtime.discharge.stop_policy import Reason,Result
from runtime.discharge.program import DischargeProgram
from runtime.discharge.cdc_interlock import InterlockFacts,OutputState,ChargePath


@dataclass(frozen=True)
class D18PairedTerminal:
    """Reviewed terminal supplied by original paired hardware owner only."""
    session_id: str
    stage_id: str
    visit: int
    tick: DischargeTick
    final_facts: InterlockFacts
    rd_off_reference: str
    bw_off_reference: str
    physical_load_off_reference: str
    through_off_exposure_reference: str
    review_reference: str


def validate_original_paired_terminal(
    result: Any, *, owner: Any, port: Any, session_id: str,
    stage_id: str, visit: int, reviewed_program,
)->D18PairedTerminal:
    if (getattr(owner,"port",None) is not port
            or getattr(owner,"physical_acceptance_proven",False) is not True):
        raise ValueError("unadmitted original paired discharge owner")
    if not isinstance(result,D18PairedTerminal):
        raise ValueError("not a terminal from original D18 paired owner")
    tick=result.tick
    facts=result.final_facts
    if (result.session_id!=session_id or result.stage_id!=stage_id
            or result.visit!=visit or type(visit) is not int or visit<1
            or not isinstance(tick,DischargeTick)
            or tick.attempt.program!=reviewed_program
            or not isinstance(facts,InterlockFacts)
            or facts.rd is not OutputState.OFF
            or facts.bw is not OutputState.OFF
            or facts.path is not ChargePath.OPEN
            or facts.nonconducting is not True
            or facts.fresh is not True or facts.safety_ok is not True
            or tick.attempt.qualified_coverage is not True
            or tick.decision.request_off is not True
            or any(type(v) is not str or not v.strip() for v in (
                result.rd_off_reference,result.bw_off_reference,
                result.physical_load_off_reference,
                result.through_off_exposure_reference,result.review_reference))):
        raise ValueError("original paired D18 terminal evidence incomplete")
    if tick.attempt.program.mode in (
            DischargeProgram.PARTIAL,DischargeProgram.LOAD_TEST):
        if (tick.decision.reason is not Reason.COMPLETE
                or tick.decision.result is not Result.PARTIAL):
            raise ValueError("paired D18 partial method not actually complete")
    return result


__all__=["D18PairedTerminal","validate_original_paired_terminal"]
