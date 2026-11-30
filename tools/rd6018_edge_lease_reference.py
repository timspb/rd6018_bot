"""Source-matched ESPHome lease predicates for the existing *test-only* VirtualESP.

A firmware-source contract emulator, not executable ESP8266 binary, not
physical Output evidence, no polling task/clock/device/port/driver.

Read the policy limits from canonical ESPHome source instead of creating a
second numeric configuration owner. The existing VirtualESP supplies time,
independent readback ages, persisted ownership flags, and output state.
The result proposes local OFF, never proves actual physical STOP latency.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import math
import re


@dataclass(frozen=True)
class EdgeLeaseLimits:
    ttl_s: float
    control_stale_s: float
    retry_s: float


@lru_cache(maxsize=1)
def canonical_edge_limits() -> EdgeLeaseLimits:
    source = (Path(__file__).resolve().parents[1]
              / "esphome/packages/rd6018_safety_lease.yaml").read_text("utf-8")
    def substitution(name: str) -> float:
        pattern = rf"^  {re.escape(name)}: \"(\d+)\""
        values = re.findall(pattern, source, flags=re.MULTILINE)
        if len(values) != 1:
            raise ValueError("ESPHome lease source setting missing/duplicated: "+name)
        return int(values[0]) / 1000
    cadence = re.findall(r"^  - interval: (\d+)s$", source, flags=re.MULTILINE)
    if len(cadence) != 1:
        raise ValueError("ESPHome lease source retry cadence missing/duplicated")
    result = EdgeLeaseLimits(
        substitution("rd6018_safety_lease_ttl_ms"),
        substitution("rd6018_safety_modbus_stale_ms"),
        float(cadence[0]),
    )
    if any(not math.isfinite(v) or v <= 0
           for v in (result.ttl_s,result.control_stale_s,result.retry_s)):
        raise ValueError("invalid canonical ESPHome safety timing")
    return result


@dataclass(frozen=True)
class EdgeLeaseEvidence:
    now_s: float
    managed_persisted: bool
    autonomous_persisted: bool
    tripped_latch: bool
    boot_quarantine: bool
    renewed_until_s: float | None
    modbus_age_s: float
    output_readback_age_s: float
    # This is an injected independent register-18 *readback*, not a command.
    output_off_readback: bool


@dataclass(frozen=True)
class EdgeLeaseInterval:
    tripped: bool
    quarantine: bool
    request_off: bool
    reason: str


def on_firmware_boot(*, managed_persisted: bool,
                     autonomous_persisted: bool) -> tuple[bool,bool]:
    """Return (boot_quarantine, lease_tripped), matching YAML on_boot.

    Managed/default/conflicting ownership enters quarantine, but the
    actual RD Output may remain ON until the periodic local OFF attempt.
    """
    if type(managed_persisted) is not bool or type(autonomous_persisted) is not bool:
        raise ValueError("persisted ESPHome owner state must be Boolean")
    if autonomous_persisted is True and managed_persisted is False:
        return False, False
    return True, managed_persisted is True


def lease_interval(facts: EdgeLeaseEvidence,
                   policy: EdgeLeaseLimits | None = None) -> EdgeLeaseInterval:
    """Model one explicit 5-second source interval with caller-owned clock.

    The local latch persists when communication subsequently recovers.
    A verified OFF can clear *boot quarantine* but cannot clear the
    managed-trip latch. Explicit OFF-only DISARM is required for that.
    """
    policy = policy or canonical_edge_limits()
    if (not isinstance(facts,EdgeLeaseEvidence)
            or not isinstance(policy,EdgeLeaseLimits)
            or type(facts.managed_persisted) is not bool
            or type(facts.autonomous_persisted) is not bool
            or type(facts.tripped_latch) is not bool
            or type(facts.boot_quarantine) is not bool
            or type(facts.output_off_readback) is not bool
            or type(facts.now_s) not in (int, float)
            or not math.isfinite(facts.now_s) or facts.now_s < 0
            or (facts.renewed_until_s is not None
                and (type(facts.renewed_until_s) not in (int, float)
                     or not math.isfinite(facts.renewed_until_s)
                     or facts.renewed_until_s < 0))):
        raise ValueError("typed finite ESPHome edge state required")

    def fresh(age: float) -> bool:
        return (type(age) in (int,float) and math.isfinite(age)
                and 0 <= age <= policy.control_stale_s)
    control_fresh = (fresh(facts.modbus_age_s)
                     and fresh(facts.output_readback_age_s))
    tripped, quarantine = facts.tripped_latch, facts.boot_quarantine
    reason = "healthy"

    if facts.managed_persisted and facts.autonomous_persisted:
        quarantine, tripped = True, True
        reason = "conflicting_persisted_owners"
    elif facts.managed_persisted:
        if (not control_fresh or facts.renewed_until_s is None
                or facts.now_s >= facts.renewed_until_s):
            tripped = True
            reason = "managed_control_stale_or_lease_expired"

    # The firmware requests Output OFF every 5 seconds while quarantined
    # or while a managed trip is latched, even when a prior OFF was sent.
    request_off = quarantine or (facts.managed_persisted and tripped)

    if quarantine and not facts.autonomous_persisted and control_fresh and facts.output_off_readback:
        quarantine = False
        # This clear occurs after the current OFF decision; no new physical
        # proof is manufactured from the execution of the command.

    return EdgeLeaseInterval(tripped,quarantine,request_off,reason)
