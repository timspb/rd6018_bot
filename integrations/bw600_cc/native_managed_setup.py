"""Original-owner CC configuration for the future BW600 managed firmware.

One owner, one existing ExecutionPort lock, one authenticated Native client.
Only control mode/setpoints/timer/fast-refresh while independently observed
OFF, RD OFF and charge path isolated. No START/STOP, no new transport or
background task. No writes on firmware 0.17 or when the manual panel owns RUN.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, isfinite
from typing import Any, Awaitable, Callable, Sequence

from integrations.bw600_cc.native_managed_dispatch import (
    ExistingOwnerManagedCCDispatch, ManagedCCReadback,
)


# DP110 timer uses 1/100 h = 36 seconds. A timer shorter than requested
# would terminate a valid CC program before its scientifically reviewed end.
TIMER_TICK_SECONDS = 36
MCU_MAX_TIMER_TICKS = 9959


def mcu_timer_ticks(max_seconds: int) -> int:
    if type(max_seconds) is not int or not (1 <= max_seconds <=
                                             MCU_MAX_TIMER_TICKS * TIMER_TICK_SECONDS):
        raise ValueError("outside_existing_MCU_timer_0_01h_range")
    return ceil(max_seconds / TIMER_TICK_SECONDS)


@dataclass(frozen=True)
class CCConfigurationReceipt:
    """An observed plan, not an MCU acknowledgement of an electrical action."""
    source_reference: str
    native_generation: str
    current_centiamps: int
    cutoff_centivolts: int
    timer_ticks: int
    refresh_reported: bool
    writes: tuple[int, ...]


def _fresh_off(snapshot: ManagedCCReadback, *, generation: str,
               time_now: float) -> bool:
    if not isinstance(snapshot, ManagedCCReadback):
        return False
    numeric = (snapshot.source_monotonic_s, snapshot.source_voltage_v,
               snapshot.measured_load_current_a, snapshot.mcu_run_age_s,
               snapshot.mcu_voltage_age_s)
    if not all(type(v) in (float, int) and isfinite(v) for v in numeric):
        return False
    return (
        snapshot.native_connection_generation == generation
        and 0 <= time_now - snapshot.source_monotonic_s <= 2.5
        and snapshot.run_off_proven is True
        and snapshot.rd_off_proven is True
        and snapshot.charge_path_nonconducting_proven is True
        and snapshot.measured_load_current_a == 0
        and 0 <= snapshot.mcu_run_age_s <= 2.5
        and 0 <= snapshot.mcu_voltage_age_s <= 2.5
        and isinstance(snapshot.original_evidence_reference, str)
        and bool(snapshot.original_evidence_reference.strip())
    )


async def prepare_cc_under_original_owner(
    *, provider: ExistingOwnerManagedCCDispatch,
    read_original: Callable[[], Awaitable[ManagedCCReadback]],
) -> CCConfigurationReceipt:
    """Apply only necessary DP changes with fresh independent readback.

    Must be called from the SAME original owner's D18 operation. A failed
    write, stale MCU frame or manual panel RUN ends preparation immediately;
    never resend uncertain DP109/112/110 or issue managed START. Physical
    operation owner must create a new provider to retry after investigation.
    """
    if not isinstance(provider, ExistingOwnerManagedCCDispatch):
        raise TypeError("original_managed_provider_required")
    if not callable(read_original):
        raise TypeError("original_live_native_readback_required")
    if provider._start_attempted or provider._stop_attempted:
        raise RuntimeError("configuration_after_managed_start_forbidden")
    if getattr(provider, "_configuration_failed", False):
        raise RuntimeError("uncertain_configuration_requires_new_D18_binding")
    if getattr(provider, "_configuration_in_progress", False):
        raise RuntimeError("concurrent_configuration_forbidden")
    lock = getattr(provider._port, "_guard_owner_lock", None)
    if lock is None or not callable(getattr(lock, "run", None)):
        raise ValueError("original_execution_port_guard_required")
    services = provider._services
    service = services.get("configure_uart_dp")
    if service is None:
        raise RuntimeError("source_firmware_configure_service_absent")
    p = provider._params
    ticks = mcu_timer_ticks(p["max_seconds"])
    sequence: tuple[tuple[int,int,str], ...] = (
        (108, 0, "mode_cc"),
        (109, p["centiamp"], "setpoint_centiamps"),
        (112, p["cutoff_centivolt"], "cutoff_centivolts"),
        (110, ticks, "timer_raw"),
        (122, 1, "fast_refresh_enabled"),
    )
    from time import monotonic

    async def perform() -> CCConfigurationReceipt:
        provider._configuration_in_progress = True
        wrote: list[int] = []
        try:
            current = await read_original()
            for dp, raw, field in sequence:
                if not _fresh_off(current, generation=provider._generation,
                                  time_now=monotonic()):
                    raise RuntimeError("owner_or_MCU_OFF_evidence_lost")
                present = getattr(current, field, None)
                if type(present) is type(raw) and present == raw:
                    continue
                # Python bool is subclass of int; use exact expected
                # types to prevent claiming unknown/malformed readback.
                if dp == 108 and type(present) is bool and present is True:
                    continue
                if dp == 122 and present is True and type(present) is bool:
                    continue
                before_reference = current.original_evidence_reference
                # A call ACK is not evidence that the MCU accepted settings.
                # Any exception is an uncertain outcome and must not retry.
                wrote.append(dp)
                await provider._client.execute_service(service, dict(dp=dp,raw=raw))
                current = await read_original()
                if not _fresh_off(current, generation=provider._generation,
                                  time_now=monotonic()):
                    raise RuntimeError("MCU_OFF_or_owner_changed_during_config")
                if current.original_evidence_reference == before_reference:
                    raise RuntimeError("MCU_configuration_not_freshly_reported")
                if dp == 108 and current.mode_cc is not True:
                    raise RuntimeError("MCU_failed_CC_mode_readback")
                if dp == 122 and current.fast_refresh_enabled is not True:
                    raise RuntimeError("MCU_failed_DP122_readback")
                if dp in (109, 112, 110) and getattr(current, field) != raw:
                    raise RuntimeError("MCU_setpoint_readback_mismatch")
            # Final snapshot must match ALL requested fields, not just
            # the last written DP. A front-panel change revokes admission.
            if (not _fresh_off(current, generation=provider._generation,
                               time_now=monotonic())
                    or current.mode_cc is not True
                    or current.setpoint_centiamps != p["centiamp"]
                    or current.cutoff_centivolts != p["cutoff_centivolt"]
                    or current.timer_raw != ticks
                    or current.fast_refresh_enabled is not True):
                raise RuntimeError("MCU_configuration_unqualified")
            provider.supply_original_readback(current)
            return CCConfigurationReceipt(
                source_reference=current.original_evidence_reference,
                native_generation=provider._generation,
                current_centiamps=p["centiamp"],
                cutoff_centivolts=p["cutoff_centivolt"],
                timer_ticks=ticks,refresh_reported=True,writes=tuple(wrote),
            )
        except BaseException:
            provider._configuration_failed = True
            raise
        finally:
            provider._configuration_in_progress = False

    return await lock.run(perform)
