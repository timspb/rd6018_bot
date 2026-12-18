"""Original-owner BW600 CC operation: one D18 attempt, one ExecutionPort.

The owner calls each method from its EXISTING session loop. No own task,
transport, timer, SQLite or lock is created. For every transition the original
D18 / paired XH interlock decides and the original physical owner dispatches.
A front-panel operation has no managed binding and can never be adopted.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable

from application.bw600_cc_owner_route import advance_managed_cc_once
from application.bw600_native_cc_bridge import BW600NativeCCBridge, NativeCCStep
from runtime.discharge.cc_operation_ownership import LoadAuthority, LoadOwnership
from runtime.discharge.cdc_interlock import Request
from runtime.discharge.offline_monitor import DischargeAttempt


class CycleStage(str, Enum):
    READY = "READY"
    START_REQUESTED = "START_REQUESTED"
    MONITORING = "MONITORING"
    STOP_REQUESTED = "STOP_REQUESTED"
    FINALIZED = "FINALIZED"


@dataclass(frozen=True)
class CCAction:
    stage: CycleStage
    request: Request
    stop_requested: bool
    off_proven: bool = False


class BW600ManagedCCCycle:
    """Positive D18 route, fully inert until existing accepted MANAGED owner.

    Managed session identity is immutable. No attempt to infer active load
    from a Native RUN bit or use stale settings to claim calibrated current.
    """

    def __init__(
        self, *, attempt: DischargeAttempt, device_reference: str,
        ownership: LoadOwnership, port: Any, owner: Any,
    ) -> None:
        if not isinstance(attempt, DischargeAttempt):
            raise TypeError("existing_D18_attempt_required")
        if not isinstance(ownership, LoadOwnership):
            raise TypeError("explicit_ownership_required")
        if ownership.authority is not LoadAuthority.MANAGED:
            raise ValueError("unowned_manual_run_cannot_create_managed_cycle")
        binding = ownership.binding
        if binding.session_id != attempt.session_id or binding.device_reference != device_reference:
            raise ValueError("managed_identity_mismatch")
        if getattr(owner, "port", None) is not port:
            raise ValueError("existing_execution_port_owner_required")
        self.attempt = attempt
        self.device_reference = device_reference
        self.ownership = ownership
        self.port = port
        self.owner = owner
        self.stage = CycleStage.READY
        self.observer = BW600NativeCCBridge(
            attempt=attempt, device_reference=device_reference,
            ownership=ownership,
        )

    async def advance_start(
        self, *, read_facts: Callable, dispatch: Callable,
        pending_switch: Callable, before_bw_on: Callable,
    ) -> CCAction:
        """Exactly one accepted BW_ON command; no auto-retry of uncertain START."""
        if self.stage is not CycleStage.READY:
            return CCAction(self.stage, Request.HOLD, False)
        if not callable(before_bw_on):
            raise ValueError("original_D18_before_BW_ON_required")
        binding = self.ownership.binding

        async def dispatch_once(request: Request) -> None:
            if request is Request.BW_ON:
                # Ambiguous start dispatch must NEVER be retried on next tick.
                self.stage = CycleStage.START_REQUESTED
                try:
                    await dispatch(request)
                except BaseException:
                    self.stage = CycleStage.STOP_REQUESTED
                    raise
            else:
                await dispatch(request)

        request = await advance_managed_cc_once(
            port=self.port, goal="DISCHARGE",
            ownership=self.ownership,
            session_id=binding.session_id,
            device_reference=binding.device_reference,
            native_generation=binding.native_generation,
            read_facts=read_facts, dispatch=dispatch_once,
            pending_switch=pending_switch,
            before_bw_on=before_bw_on,
        )
        if request is Request.BW_ON:
            # START is dispatched, not yet physically qualified as running.
            self.stage = CycleStage.START_REQUESTED
        return CCAction(self.stage, request, False)

    async def advance_prepared_start(
        self, *, provider: Any, read_original: Callable,
        read_facts: Callable, pending_switch: Callable,
        before_bw_on: Callable,
    ) -> CCAction:
        """One external START intent: prepare OFF settings then guarded BW_ON.

        Holds the original task-reentrant ExecutionPort lock across the
        entire configuration/START transaction. No separate actuator and
        no retry on ambiguous command. The D18 interlock checks live XH/RD
        facts again immediately before BW_ON. This is source-only until
        an actual physically accepted owner is installed.
        """
        from integrations.bw600_cc.native_managed_dispatch import (
            ExistingOwnerManagedCCDispatch,
        )
        from integrations.bw600_cc.native_managed_setup import (
            prepare_cc_under_original_owner,
        )
        if self.stage is not CycleStage.READY:
            return CCAction(self.stage, Request.HOLD, False)
        if not isinstance(provider, ExistingOwnerManagedCCDispatch):
            raise TypeError("candidate_managed_native_provider_required")
        binding = self.ownership.binding
        if (provider._owner is not self.owner or provider._port is not self.port
                or provider._session_id != binding.session_id
                or provider._generation != binding.native_generation):
            raise ValueError("provider_not_bound_to_original_D18_owner")
        lock = getattr(self.port, "_guard_owner_lock", None)
        if lock is None or not callable(getattr(lock, "run", None)):
            raise ValueError("original_execution_port_lock_missing")

        async def original_transaction() -> CCAction:
            await prepare_cc_under_original_owner(
                provider=provider, read_original=read_original,
            )
            return await self.advance_start(
                read_facts=read_facts, dispatch=provider.dispatch,
                pending_switch=pending_switch, before_bw_on=before_bw_on,
            )

        return await lock.run(original_transaction)

    def observe_native(self, *, entity: str, value: str, received_s: float,
                       physical=None, cancel: bool = False) -> NativeCCStep:
        """Only D18's existing synchronous callback path processes samples."""
        if self.stage is CycleStage.FINALIZED:
            raise RuntimeError("D18_cycle_already_finalized")
        if self.stage is CycleStage.READY:
            # A user pressing panel START does not attach it to a D18 attempt.
            raise RuntimeError("no_managed_START_dispatched")
        result = self.observer.step(
            entity=entity, value=value, received_s=received_s,
            physical=physical, cancel=cancel,
        )
        self.attempt = self.observer.attempt
        if result.request_off:
            self.stage = CycleStage.STOP_REQUESTED
        elif (self.stage is CycleStage.START_REQUESTED
              and result.native_pair_received
              and self.attempt.last_sample is not None):
            self.stage = CycleStage.MONITORING
        return result

    def accept_original_tick(self, tick: Any) -> None:
        """Accept a tick ALREADY computed by the sole existing D18 reducer.

        This is the positive route for a pre-qualified hardware observation
        from the existing owner, without parsing Native bytes a second time.
        An unrelated attempt or a regression in the original sequence is
        rejected; the cycle does not award Ah independently.
        """
        from runtime.discharge.offline_monitor import DischargeTick
        if self.stage not in (CycleStage.START_REQUESTED, CycleStage.MONITORING):
            raise ValueError("original_D18_cycle_not_actively_awaiting_tick")
        if not isinstance(tick, DischargeTick):
            raise TypeError("existing_D18_tick_required")
        earlier = self.attempt
        current = tick.attempt
        if (current.session_id != earlier.session_id
                or current.program != earlier.program
                or current.start_monotonic_s != earlier.start_monotonic_s
                or current.sample_count < earlier.sample_count
                or current.observed_ah < earlier.observed_ah
                or current.observed_wh < earlier.observed_wh
                or (earlier.last_sample is not None
                    and current.last_sample is not None
                    and current.last_sample.monotonic_s <= earlier.last_sample.monotonic_s)):
            raise ValueError("foreign_or_replayed_D18_tick")
        self.attempt = current
        self.observer.attempt = current
        if tick.decision.request_off:
            self.stage = CycleStage.STOP_REQUESTED
        elif current.last_sample is not None:
            self.stage = CycleStage.MONITORING

    def expire(self) -> NativeCCStep:
        if self.stage is CycleStage.FINALIZED:
            raise RuntimeError("D18_cycle_already_finalized")
        if self.stage is CycleStage.READY:
            raise RuntimeError("no_managed_START_dispatched")
        result = self.observer.expire_unobserved()
        self.attempt = self.observer.attempt
        if result.request_off:
            self.stage = CycleStage.STOP_REQUESTED
        return result

    async def advance_stop(
        self, *, read_facts: Callable, dispatch: Callable,
        pending_switch: Callable,
    ) -> CCAction:
        """Original paired owner STOP, never a separate ESPHome button call.

        Physical OFF must still be checked in the canonical D18 terminal.
        Stop is requested only if this cycle holds the original MANAGED
        binding and its D18 reducer has latched a STOP.
        """
        if self.stage is not CycleStage.STOP_REQUESTED:
            return CCAction(self.stage, Request.HOLD, False)
        b = self.ownership.binding
        request = await advance_managed_cc_once(
            port=self.port, goal="STOP",
            ownership=self.ownership, session_id=b.session_id,
            device_reference=b.device_reference,
            native_generation=b.native_generation,
            read_facts=read_facts, dispatch=dispatch,
            pending_switch=pending_switch,
        )
        return CCAction(self.stage, request, True)

    def accept_original_terminal(self, terminal: Any, *, stage_id: str,
                                 visit: int, reviewed_program) -> CCAction:
        """Delegate terminal validation; never turn MCU RUN=OFF into proof."""
        if self.stage is not CycleStage.STOP_REQUESTED:
            raise ValueError("D18_STOP_not_latched")
        from application.research_discharge_handoff import validate_original_paired_terminal
        if getattr(terminal, "tick", None) is None or terminal.tick.attempt != self.attempt:
            raise ValueError("terminal_must_match_current_D18_attempt")
        validate_original_paired_terminal(
            terminal, owner=self.owner, port=self.port,
            session_id=self.attempt.session_id, stage_id=stage_id,
            visit=visit, reviewed_program=reviewed_program,
        )
        self.stage = CycleStage.FINALIZED
        return CCAction(self.stage, Request.HOLD, True, True)
