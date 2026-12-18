"""Bridge existing Native frame callbacks to the original D18 discharge owner.

No transport, START, output write, worker, lock, timer or second database.
Partial asynchronous frames never become evidence of a physical load or ADC.
The original session owner supplies its independently qualified A1-A7 witness.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from application.bw600_existing_discharge_tick import advance_existing_bw600_discharge
from application.research_discharge_handoff import stop_original_paired_owner
from runtime.discharge.bw600_candidate_reader import (
    BW600CandidateReader, CandidateTransport, ExternalWitness,
)
from runtime.discharge.bw600_native_frames import NativeFrameStream
from runtime.discharge.offline_monitor import DischargeAttempt, DischargeTick, observe_discharge
from runtime.discharge.stop_policy import Decision, Exposure, Reason, Result


@dataclass(frozen=True)
class NativeCCStep:
    tick: DischargeTick
    native_pair_received: bool

    @property
    def request_off(self) -> bool:
        return self.tick.decision.request_off

    @property
    def start_authorized(self) -> bool:
        return False


def _pending_observation(attempt: DischargeAttempt) -> DischargeTick:
    """A UI-only placeholder between callbacks, NOT a monitor safety tick."""
    t = attempt.last_sample.monotonic_s if attempt.last_sample else attempt.start_monotonic_s
    e = Exposure(max(0., t-attempt.start_monotonic_s),
                 max(0., t-attempt.start_monotonic_s),
                 attempt.observed_ah, attempt.observed_wh, False)
    return DischargeTick(
        attempt, Decision(Reason.CONTINUE, Result.PENDING, False),
        e, 0., 0.,
    )


class BW600NativeCCBridge:
    """One Native connection generation supplied by the existing D18 owner."""

    def __init__(self, *, device_reference: str, attempt: DischargeAttempt):
        if not isinstance(attempt, DischargeAttempt):
            raise TypeError("existing_D18_attempt_required")
        self.attempt = attempt
        self._stream = NativeFrameStream()
        self._reader = BW600CandidateReader(
            CandidateTransport.WIFI, device_reference,
        )
        self._previous_witness: ExternalWitness | None = None

    def step(
        self, *, entity: str, value: str, received_s: float,
        physical: ExternalWitness | None = None,
        cancel: bool = False,
    ) -> NativeCCStep:
        if self.attempt.stopped:
            return NativeCCStep(observe_discharge(self.attempt, None), False)
        if (type(received_s) not in (int, float)
                or not isfinite(received_s) or received_s < 0):
            raise ValueError("valid_receipt_time_required")
        if physical is not None and not isinstance(physical, ExternalWitness):
            raise TypeError("external_A1_A7_witness_required")
        if type(cancel) is not bool:
            raise TypeError("explicit_cancel_required")
        if cancel:
            # Never defer a STOP behind arrival of the settings half-frame.
            tick = observe_discharge(self.attempt, None, cancel=True)
            self.attempt = tick.attempt
            return NativeCCStep(tick, False)
        try:
            self._stream.ingest(entity, value, received_s)
            pair = self._stream.take(received_s)
        except (ValueError, TypeError, OverflowError):
            pair = None
        if pair is None:
            # One missing half-frame is NOT a failed tick: callbacks are
            # asynchronous. The original owner enforces the deadline.
            if self._stream.invalid:
                tick = observe_discharge(self.attempt, None)
                self.attempt = tick.attempt
                return NativeCCStep(tick, False)
            return NativeCCStep(_pending_observation(self.attempt), False)
        tick = advance_existing_bw600_discharge(
            self.attempt, reader=self._reader,
            wire_live=pair, wire_settings=None,
            physical=physical, previous_physical=self._previous_witness,
            cancel=cancel,
        )
        self.attempt = tick.attempt
        if physical is not None and not tick.decision.request_off:
            self._previous_witness = physical
        return NativeCCStep(tick, True)

    def expire_unobserved(self) -> NativeCCStep:
        """Owner's existing freshness deadline elapsed without accepted data."""
        tick = observe_discharge(self.attempt, None)
        self.attempt = tick.attempt
        return NativeCCStep(tick, False)

    async def request_original_stop(self, *, owner, port) -> bool:
        """Delegate ONLY to original paired D18 owner. No independent writer."""
        if not self.attempt.stopped or not self.attempt.stop.request_off:
            return False
        return await stop_original_paired_owner(owner, port)
