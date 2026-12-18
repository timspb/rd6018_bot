"""Installed ESPHome 0.17 trial service adapter for the ORIGINAL paired owner.

No network connection or UI entrypoint here: the accepted D18 physical owner
injects its already authenticated BW600 API client and original services.
The caller MUST run it only as the dispatch callback under the original
ExecutionPort lock, with fresh independently qualified RD/BW/XH interlock.
The ESPHome 0.17 local firmware itself limits trial START to 0.5/1.0 A,
12.2-14.5 V source, cutoff 12 V and a 10-second watchdog; this provider
does not circumvent or broaden those limits. It is not a full CC profile driver.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any, Sequence

from runtime.discharge.cdc_interlock import Request
from runtime.discharge.cc_operation_ownership import LoadOwnership


@dataclass(frozen=True)
class TrialReadback:
    """Fresh report supplied by the existing original physical owner."""
    source_voltage_v: float
    current_a: float
    run_off: bool
    rd_off_proven: bool
    path_nonconducting_proven: bool
    mode_cc: bool
    setpoint_centiamps: int
    cutoff_centivolts: int
    timer_raw: int
    mcu_report_age_s: float
    source_reference: str

    def eligible(self, *, centiamps: int) -> bool:
        return bool(
            centiamps in (50, 100)
            and type(self.source_voltage_v) in (float, int)
            and isfinite(self.source_voltage_v)
            and 12.2 <= self.source_voltage_v <= 14.5
            and self.current_a == 0
            and self.run_off is True
            and self.rd_off_proven is True
            and self.path_nonconducting_proven is True
            and self.mode_cc is True
            and type(self.setpoint_centiamps) is int
            and self.setpoint_centiamps == centiamps
            and self.cutoff_centivolts == 1200
            and self.timer_raw in (1, 2)
            and type(self.mcu_report_age_s) in (int, float)
            and isfinite(self.mcu_report_age_s)
            and 0 <= self.mcu_report_age_s <= 2.5
            and isinstance(self.source_reference, str)
            and bool(self.source_reference.strip())
        )


class ExistingOwnerNativeTrialDispatch:
    """Single accepted callback for the original owner's BW_ON/BW_OFF.

    A service-call acknowledgment is NOT independent physical RUN or OFF.
    This adapter must never be directly wired to a Telegram command.
    """

    def __init__(
        self, *, client: Any, services: Sequence[Any],
        ownership: LoadOwnership, session_id: str,
        device_reference: str, native_generation: str,
        accepted_owner: Any, port: Any, centiamps: int,
    ) -> None:
        if not ownership.permits_managed_configuration(
            session_id=session_id, device_reference=device_reference,
            native_generation=native_generation,
        ):
            raise ValueError("unadmitted_manual_operation")
        if getattr(accepted_owner, "port", None) is not port:
            raise ValueError("original_execution_port_identity_mismatch")
        if getattr(accepted_owner, "physical_acceptance_proven", False) is not True:
            raise ValueError("original_physical_A1_A7_acceptance_missing")
        if centiamps not in (50, 100) or type(centiamps) is not int:
            raise ValueError("only_installed_0_17_trial_contract_supported")
        if not callable(getattr(client, "execute_service", None)):
            raise ValueError("original_authenticated_API_client_required")
        self._client = client
        self._services = {getattr(s, "name", None): s for s in services}
        self._centiamps = centiamps
        self._start_attempted = False
        self._readback: TrialReadback | None = None

    def supply_original_readback(self, readback: TrialReadback) -> None:
        """Caller rechecks before START under the same original serial lock."""
        if not isinstance(readback, TrialReadback):
            raise TypeError("independent_original_readback_required")
        self._readback = readback

    async def dispatch(self, request: Request) -> None:
        """May be passed only to original paired owner guarded operation."""
        if request is Request.BW_ON:
            if self._start_attempted:
                raise RuntimeError("BW600_trial_start_must_never_replay")
            # Mark as attempted BEFORE crossing the network; on timeout
            # never issue another START to recover the uncertain outcome.
            self._start_attempted = True
            if (self._readback is None
                    or not self._readback.eligible(centiamps=self._centiamps)):
                raise RuntimeError("BW600_trial_start_readback_invalid")
            name = "start_cc_trial"
            values = {"centiamp": self._centiamps}
        elif request is Request.BW_OFF:
            # STOP of an already accepted managed operation must remain
            # available even when telemetry is stale or parameters changed.
            name = "stop_cc_trial"
            values = {}
        else:
            raise ValueError("BW600_trial_does_not_dispatch_RD_or_XH_requests")
        service = self._services.get(name)
        if service is None:
            raise RuntimeError("installed_native_trial_service_absent")
        await self._client.execute_service(service, values)
