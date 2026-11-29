"""D21-D26 XH-CDC-MK *decision-only* interlock; no switch driver.

Port of Pb-Research tools/d22_cdc_contract.py, with epoch/revision-bound
physical path evidence from D26. This is NOT a second execution owner.
It returns proposals for the existing serial ExecutionPort; no code here
dispatches any physical command. The purchased R4-like board and FX
firmware have UNKNOWN standalone path control capability until A1-A5.

Mode selection, STOP, settings, switch attempt, reconnection and local
panel changes may alter GPIO; discard old path evidence before them.
RUN/ACK, host flags or reading a software GPIO OUT bit cannot prove path
conduction/nonconduction.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite


class OutputState(str, Enum):
    ON = "ON"
    OFF = "OFF"
    UNKNOWN = "UNKNOWN"


class ChargePath(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    UNKNOWN = "UNKNOWN"


class Request(str, Enum):
    STOP_ALL = "STOP_ALL"
    RD_OFF = "RD_OFF"
    BW_OFF = "BW_OFF"
    OPEN_PATH = "OPEN_PATH"
    CLOSE_PATH = "CLOSE_PATH"
    RD_ON = "RD_ON"
    BW_ON = "BW_ON"
    WAIT = "WAIT"
    HOLD = "HOLD"


@dataclass(frozen=True)
class PathEvidence:
    path: ChargePath
    epoch: int
    revision: int
    physically_qualified: bool
    independent_nonconduction_proven: bool = False
    independently_charge_ready: bool = False
    reference: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.path, ChargePath):
            raise ValueError("path_enum_required")
        if type(self.epoch) is not int or self.epoch < 0:
            raise ValueError("path_epoch_invalid")
        if type(self.revision) is not int or self.revision < 0:
            raise ValueError("path_revision_invalid")
        if not isinstance(self.reference, str):
            raise ValueError("path_reference_invalid")


def applicable_path(
    evidence: PathEvidence | None, *, epoch: int, revision: int,
) -> tuple[ChargePath, bool, bool]:
    if (not isinstance(evidence, PathEvidence)
            or evidence.epoch != epoch or evidence.revision != revision
            or evidence.physically_qualified is not True
            or not evidence.reference.strip()):
        return ChargePath.UNKNOWN, False, False
    if evidence.path is ChargePath.OPEN and evidence.independent_nonconduction_proven is True:
        return ChargePath.OPEN, True, False
    if evidence.path is ChargePath.CLOSED and evidence.independently_charge_ready is True:
        return ChargePath.CLOSED, False, True
    return ChargePath.UNKNOWN, False, False


@dataclass(frozen=True)
class InterlockFacts:
    rd: OutputState = OutputState.UNKNOWN
    bw: OutputState = OutputState.UNKNOWN
    path: ChargePath = ChargePath.UNKNOWN
    fresh: bool | None = False
    independent_switch_control: bool | None = None
    safety_ok: bool | None = False
    admitted: bool | None = False
    nonconducting: bool | None = False
    charge_path_ready: bool | None = False


def propose_next(goal: str, facts: InterlockFacts) -> Request:
    """Next *proposal* only, same D22 STOP-before-MAKE priority.

    The existing GuardExecutionOwnerLock/ExecutionPort is the only place
    permitted to inspect current physical state and execute a request.
    When no independent XH switch control exists, return HOLD rather than
    manufacture a GPIO or Tuya command.
    """
    if goal not in ("CHARGE", "DISCHARGE", "REST", "STOP"):
        return Request.HOLD
    if not isinstance(facts, InterlockFacts):
        return Request.STOP_ALL
    if facts.fresh is not True or facts.safety_ok is not True:
        return Request.STOP_ALL
    if facts.rd is not OutputState.OFF and facts.bw is not OutputState.OFF:
        return Request.STOP_ALL
    if goal == "STOP":
        if facts.rd is not OutputState.OFF:
            return Request.RD_OFF
        if facts.bw is not OutputState.OFF:
            return Request.BW_OFF
        if (facts.independent_switch_control is True
                and facts.path is not ChargePath.OPEN):
            return Request.OPEN_PATH
        return Request.HOLD
    if facts.rd is not OutputState.OFF and facts.bw is not OutputState.OFF:
        return Request.STOP_ALL
    if goal == "CHARGE":
        if facts.bw is not OutputState.OFF:
            return Request.BW_OFF
        if facts.rd is OutputState.ON:
            return (Request.WAIT
                    if facts.path is ChargePath.CLOSED
                    and facts.charge_path_ready is True
                    and facts.admitted is True else Request.RD_OFF)
        if facts.rd is not OutputState.OFF:
            return Request.RD_OFF
        if facts.path is not ChargePath.CLOSED:
            return (Request.CLOSE_PATH
                    if facts.independent_switch_control is True
                    and facts.admitted is True else Request.HOLD)
        if facts.charge_path_ready is True and facts.admitted is True:
            return Request.RD_ON
        return Request.HOLD
    if facts.rd is not OutputState.OFF:
        return Request.RD_OFF
    if facts.bw is OutputState.ON and goal == "DISCHARGE":
        return (Request.WAIT
                if facts.path is ChargePath.OPEN
                and facts.nonconducting is True
                and facts.admitted is True else Request.BW_OFF)
    if facts.bw is not OutputState.OFF:
        return Request.BW_OFF
    if facts.path is not ChargePath.OPEN:
        return (Request.OPEN_PATH
                if facts.independent_switch_control is True else Request.HOLD)
    if facts.nonconducting is not True:
        return Request.HOLD
    if goal == "REST":
        return Request.WAIT
    return Request.BW_ON if facts.admitted is True else Request.HOLD


def qualified_terminal_path_loss(
    u_rd: float, u_battery: float, current_a: float, *,
    independent_simultaneous_evidence: bool,
    uncertainty_v: float, uncertainty_i: float,
) -> tuple[float, float, tuple[float, float]] | None:
    """Matched U_RD/U_BAT delta: includes contacts/wires; not diode correction."""
    values = (u_rd, u_battery, current_a, uncertainty_v, uncertainty_i)
    if (independent_simultaneous_evidence is not True
            or not all(type(x) in (int, float)
                       and isfinite(x) and x >= 0 for x in values)
            or current_a <= uncertainty_i):
        return None
    delta = u_rd - u_battery
    if delta + uncertainty_v < 0:
        return None
    return (delta, current_a * delta,
            (max(0, delta - uncertainty_v) * max(0, current_a - uncertainty_i),
             max(0, delta + uncertainty_v) * (current_a + uncertainty_i)))
