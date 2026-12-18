"""Full CC 0.18 SOURCE-CANDIDATE Native provider, original owner ONLY.

The matching firmware source is an OFFLINE compiled candidate, NOT installed.
This module is not registered by the Telegram UI or production composition.
Original D18/ExecutionPort owns the physical transaction and the one lock.
No API socket, polling task, database or independent actuator is created.

The existing 0.17-manual-compatible hardware must NEVER receive these new
services. No automated fallback to generic Tuya DP104, manual panel or
unqualified settings is allowed.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from time import monotonic
from typing import Any, Sequence

from runtime.discharge.cc_operation_ownership import LoadOwnership
from runtime.discharge.cc_profiles import ResolvedCC, Scope
from runtime.discharge.bw600_capability import BW600Assembly
from runtime.discharge.cdc_interlock import Request


@dataclass(frozen=True)
class ManagedCCReadback:
    """Witness prepared and refreshed by the existing D18 physical owner."""
    source_voltage_v: float
    source_monotonic_s: float
    native_connection_generation: str
    run_off_proven: bool
    rd_off_proven: bool
    charge_path_nonconducting_proven: bool
    mode_cc: bool
    measured_load_current_a: float
    setpoint_centiamps: int
    cutoff_centivolts: int
    timer_raw: int
    mcu_run_age_s: float
    mcu_voltage_age_s: float
    fast_refresh_enabled: bool
    fast_refresh_age_s: float
    original_evidence_reference: str


@dataclass(frozen=True)
class ManagedCCSettings:
    profile: ResolvedCC
    max_seconds: int
    assembly: BW600Assembly

    def service_params(self) -> dict[str, int]:
        p=self.profile
        if not isinstance(p, ResolvedCC):
            raise TypeError("resolved_CC_profile_required")
        # DP110 is the actual MCU timer in centihours (one tick = 36 s).
        # Its max 9959 is a device-protocol limit, not a software cap.
        if type(self.max_seconds) is not int or not 1 <= self.max_seconds <= 9959 * 36:
            raise ValueError("MCU_native_timer_range_exceeded")
        if not isinstance(self.assembly, BW600Assembly):
            raise TypeError("independently_reviewed_physical_assembly_required")
        if p.scope not in (Scope.PACK, Scope.CELL):
            raise ValueError("known_discharge_scope_required")
        current_raw=round(p.current_a * 100)
        cutoff_raw=round(p.cutoff_v * 100)
        if (abs(current_raw / 100 - p.current_a) > 1e-6
                or abs(cutoff_raw / 100 - p.cutoff_v) > 1e-6):
            raise ValueError("setpoint_not_representable_in_MCU_units")
        if not 2 <= current_raw <= self.assembly.maximum_current_a * 100:
            raise ValueError("CC_current_exceeds_real_power_assembly_rating")
        if not 100 <= cutoff_raw < 20000:
            raise ValueError("MCU_supported_voltage_cutoff_1_to_200V")
        scope = 0 if p.scope is Scope.PACK else 1
        return dict(centiamp=current_raw, cutoff_centivolt=cutoff_raw,
                    max_seconds=self.max_seconds, scope=scope)


class ExistingOwnerManagedCCDispatch:
    """0.18 Native service dispatch, never an independent hardware owner."""

    def __init__(
        self, *, client: Any, services: Sequence[Any],
        ownership: LoadOwnership, session_id: str,
        device_reference: str, native_generation: str,
        accepted_owner: Any, port: Any, settings: ManagedCCSettings,
    ) -> None:
        if not isinstance(ownership, LoadOwnership):
            raise TypeError("explicit_managed_ownership_required")
        if not ownership.permits_managed_configuration(
            session_id=session_id, device_reference=device_reference,
            native_generation=native_generation,
        ):
            raise ValueError("foreign_or_manual_session_cannot_control_BW600")
        if (getattr(accepted_owner,"port",None) is not port
                or getattr(accepted_owner,"physical_acceptance_proven",False)
                is not True):
            raise ValueError("original_accepted_execution_owner_required")
        if not callable(getattr(client,"execute_service",None)):
            raise ValueError("original_authenticated_API_client_required")
        if not isinstance(settings, ManagedCCSettings):
            raise TypeError("reviewed_CC_settings_required")
        self._params=settings.service_params()
        self._assembly=settings.assembly
        self._owner=accepted_owner
        self._port=port
        self._client=client
        self._generation=native_generation
        self._session_id=session_id
        self._services={getattr(s,"name",None):s for s in services}
        self._start_attempted=False
        self._stop_attempted=False
        self._last_renewal=None
        self._readback:ManagedCCReadback|None=None

    def supply_original_readback(self, readback: ManagedCCReadback) -> None:
        if not isinstance(readback,ManagedCCReadback):
            raise TypeError("original_physical_readback_required")
        self._readback=readback

    def _admitted_start(self) -> bool:
        f=self._readback
        p=self._params
        if f is None: return False
        elapsed=monotonic()-f.source_monotonic_s
        numeric=(f.source_voltage_v,f.measured_load_current_a,
                 f.mcu_run_age_s,f.mcu_voltage_age_s,
                 f.fast_refresh_age_s)
        if not all(type(v) in (float,int) and isfinite(v) for v in numeric):
            return False
        if (type(f.source_monotonic_s) not in (int,float)
                or not isfinite(f.source_monotonic_s)
                or not 0 <= elapsed <= 2.5
                or f.native_connection_generation!=self._generation
                or f.run_off_proven is not True
                or f.rd_off_proven is not True
                or f.charge_path_nonconducting_proven is not True
                or f.mode_cc is not True
                or f.measured_load_current_a!=0
                or f.setpoint_centiamps!=p["centiamp"]
                or f.cutoff_centivolts!=p["cutoff_centivolt"]
                or type(f.timer_raw) is not int
                or f.timer_raw != (p["max_seconds"] + 35) // 36
                or not 0<=f.mcu_run_age_s<=2.5
                or not 0<=f.mcu_voltage_age_s<=2.5
                or f.fast_refresh_enabled is not True
                or not 0<=f.fast_refresh_age_s<=70
                or not isinstance(f.original_evidence_reference,str)
                or not f.original_evidence_reference.strip()):
            return False
        voltage=f.source_voltage_v
        cut=p["cutoff_centivolt"]/100
        return (voltage > cut and
                self._assembly.admits_requested_electrical_envelope(
                    current_a=p["centiamp"]/100,
                    voltage_v=voltage,
                ))

    async def dispatch(self, request: Request) -> None:
        """Only BW requests from the original guarded paired owner."""
        if request is Request.BW_ON:
            if self._start_attempted:
                raise RuntimeError("managed_CC_START_replay_forbidden")
            if getattr(self,"_configuration_failed",False) or getattr(self,"_configuration_in_progress",False):
                raise RuntimeError("managed_CC_configuration_not_qualified")
            self._start_attempted=True
            if not self._admitted_start():
                raise RuntimeError("managed_CC_original_preflight_not_fresh")
            name="start_cc_managed"
            args=dict(self._params)
        elif request is Request.BW_OFF:
            self._stop_attempted=True
            name="stop_cc_managed"
            args={}
        else:
            raise ValueError("RD_and_XH_actions_belong_to_original_execution_owner")
        service=self._services.get(name)
        if service is None:
            raise RuntimeError("candidate_0_18_native_service_not_installed")
        await self._client.execute_service(service,args)

    async def renew_under_original_lock(self, *, tick: Any) -> bool:
        """Called by the existing D18 monitor tick; no extra timer/task.

        An unresponsive bot stops renewing, triggering the candidate
        firmware's local 30s managed-only deadline. A manual RUN is NEVER
        renewed or stopped via this method.
        """
        from runtime.discharge.offline_monitor import DischargeTick
        from runtime.discharge.samples import sample_proven
        if not self._start_attempted or self._stop_attempted:
            return False
        if not isinstance(tick, DischargeTick) or tick.decision.request_off:
            return False
        attempt=tick.attempt
        sample=attempt.last_sample
        if (attempt.session_id!=self._session_id
                or attempt.qualified_coverage is not True
                or sample is None or not sample_proven(sample)
                or not 0 <= monotonic()-sample.monotonic_s <= 2.5):
            return False
        lock=getattr(self._port,"_guard_owner_lock",None)
        if lock is None or not callable(getattr(lock,"run",None)):
            raise ValueError("original_guard_owner_lock_required")
        service=self._services.get("renew_cc_managed")
        if service is None:
            raise RuntimeError("candidate_0_18_lease_service_not_installed")
        async def perform():
            await self._client.execute_service(service,{})
            self._last_renewal=monotonic()
        await lock.run(perform)
        return True
