"""Deterministic Modbus/Native behavioral emulator for RD6018 dry-run.

This executes real Python ExecutionPort and D084 clearance code against a modeled
ESP control plane. It is not the ESP8266 firmware binary or physical RD6018.
No network, real device, or production control transport is imported.
"""
from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass, field
from time import monotonic
from types import SimpleNamespace

from application.execution_port import ExecutionPort
from application.guard_execution_owner_lock import GuardExecutionOwnerLock
from application.session_recovery_guard import SessionRecoveryGuard, RecoveryGuardState
from tools.rd6018_edge_lease_reference import (
    EdgeLeaseEvidence, canonical_edge_limits, on_firmware_boot, lease_interval,
)


@dataclass
class RDRegisters:
    """RD6018 register-based virtual hardware; FC03/FC06 are the only writers."""
    registers: dict[int, int] = field(default_factory=lambda: {
        8: 1440, 9: 200, 16: 0, 17: 0, 18: 0, 67: 0, 68: 0,
    })
    writes: list[tuple[int, int]] = field(default_factory=list)
    fail_writes: bool = False

    def fc03(self, address: int, count: int = 1) -> tuple[int, ...]:
        if count <= 0 or count > 32:
            raise ValueError("invalid FC03 count")
        return tuple(self.registers.get(i, 0) for i in range(address, address + count))

    def fc06(self, address: int, value: int) -> int:
        if self.fail_writes:
            raise OSError("injected Modbus write failure")
        if address not in (8, 9, 18):
            raise ValueError("write forbidden")
        if not isinstance(value, int) or not 0 <= value <= 65535:
            raise ValueError("out-of-range register value")
        if address == 18 and value not in (0, 1):
            raise ValueError("invalid R18")
        self.registers[address] = value
        self.writes.append((address, value))
        return value


@dataclass
class VirtualESP:
    """Observable edge runtime: Modbus, Native stream, lease, boot and faults."""
    rd: RDRegisters = field(default_factory=RDRegisters)
    autonomous: bool = False
    managed: bool = False
    connected: bool = True
    generation: int = 1
    lease_deadline: float | None = None
    logical_clock: float = 0.0
    modbus_age_s: float = 0.5
    output_age_s: float = 0.5
    # The new test fixture starts after an accepted virtual OFF/readback.
    # A real/default firmware boot starts quarantined; reboot/power_cycle
    # model that source-boot state explicitly below.
    lease_tripped: bool = False
    boot_quarantine: bool = False
    # Test-only local Modbus R18 proof is independent from Native callbacks.
    local_output_readback_on: bool = False
    last_edge_interval_s: float = 0.0
    callback_delay_s: float = 0.0
    current_a: float = 0.0
    commands: list[str] = field(default_factory=list)
    callback_generation: int = 1
    last_callback: float = field(default_factory=monotonic)
    current_callback: float = field(default_factory=monotonic)

    def publish(self) -> None:
        self.last_callback = monotonic()
        self.current_callback = self.last_callback
        self.callback_generation = self.generation

    def publish_control_readback(self) -> None:
        """Inject fresh synthetic Modbus + R18 proof, never a command ACK."""
        self.modbus_age_s = 0.0
        self.output_age_s = 0.0
        self.local_output_readback_on = self.rd.fc03(18)[0] != 0
        self.publish()

    def connect(self) -> None:
        self.connected = True
        self.generation += 1
        # TCP reconnect is not a fresh Native subscription sample.
        # callback_generation remains old until explicit publish/readback.

    def disconnect(self) -> None:
        self.connected = False

    def reboot(self) -> None:
        """ESP-only reboot: persisted managed/auto bits survive, no instant OFF.

        YAML on_boot latches quarantine; the first periodic source interval
        requests local OFF later. R18 may remain ON in this synthetic gap.
        """
        self.generation += 1
        self.connected = True
        self.boot_quarantine, self.lease_tripped = on_firmware_boot(
            managed_persisted=self.managed,
            autonomous_persisted=self.autonomous,
        )
        self.lease_deadline = None  # Heartbeat timestamp is RAM-only.
        self.modbus_age_s = float("inf")
        self.output_age_s = float("inf")
        self.local_output_readback_on = True  # No fresh OFF proof after boot.
        self.last_edge_interval_s = self.logical_clock
        # Boot alone does not provide an ESP Native sensor callback.

    def power_cycle(self) -> None:
        """RD6018 + integrated ESP shared-supply restart, not ESP soft reboot.

        PSU Boot Power (R68) determines the hardware Output state *before*
        the edge is ready. Never fake a successful ESP-issued OFF during
        the power loss. Model persisted AUTONOMOUS as authority only, not
        as a request to energize the output.
        """
        self.connected = False
        self.current_a = 0.0
        self.rd.registers[18] = int(bool(self.rd.fc03(68)[0] & 1))
        self.lease_deadline = None
        # The physical managed/autonomous owner bits are persisted; no
        # automatic release of management or evidence after power restore.
        self.boot_quarantine, self.lease_tripped = on_firmware_boot(
            managed_persisted=self.managed,
            autonomous_persisted=self.autonomous,
        )
        self.modbus_age_s = float("inf")
        self.output_age_s = float("inf")
        self.local_output_readback_on = True  # Unknown after shared restart.
        self.last_edge_interval_s = self.logical_clock
        self.generation += 1
        self.connected = True
        # Power restored != fresh Modbus/Native callback.

    def tick(self, delta_s: float) -> None:
        """Advance one logical clock through complete 5s source intervals.

        No physical latency guarantees: simulated local OFF can fail.
        Fresh direct R18 proof is injected ONLY via publish_control_readback,
        never from the modeled OFF command or a Native callback.
        """
        if type(delta_s) not in (int, float) or not math.isfinite(delta_s) or delta_s < 0:
            raise ValueError("valid simulated time increment required")
        until_s = self.logical_clock + delta_s
        # Time must continue advancing even if an OFF Modbus write fails:
        # the next interval retries; an exception cannot rewind the clock.
        self.logical_clock = until_s
        cadence = canonical_edge_limits().retry_s
        while self.last_edge_interval_s + cadence <= until_s:
            self.last_edge_interval_s += cadence
            # The independently scheduled intrinsic-safety interval is also
            # 5s in the current ESPHome source.
            if self.rd.fc03(16)[0] not in (0, 1, 2):
                self.rd.fc06(18, 0)
                self.current_a = 0.0
            outcome = lease_interval(EdgeLeaseEvidence(
                now_s=self.last_edge_interval_s,
                managed_persisted=self.managed,
                autonomous_persisted=self.autonomous,
                tripped_latch=self.lease_tripped,
                boot_quarantine=self.boot_quarantine,
                renewed_until_s=self.lease_deadline,
                modbus_age_s=self.modbus_age_s,
                output_readback_age_s=self.output_age_s,
                output_off_readback=not self.local_output_readback_on,
            ))
            self.lease_tripped = outcome.tripped
            self.boot_quarantine = outcome.quarantine
            if outcome.request_off:
                try:
                    self.rd.fc06(18, 0)
                except OSError:
                    # Physical communication/write failure: ESP's periodic
                    # lease safety cannot magically force R18 OFF. Continue
                    # retrying on later 5 s intervals without clearing the
                    # tripped latch or fabricating a lower output current.
                    pass
                else:
                    self.current_a = 0.0
        # Periodic safety scheduling is not a Modbus or Native ADC read.
        # Do not manufacture fresh callback evidence by ticking a timer.

    def arm_managed(self) -> bool:
        policy = canonical_edge_limits()
        if (self.autonomous or self.boot_quarantine or self.lease_tripped
                or not self.connected or self.rd.fc03(18)[0] != 0
                or self.modbus_age_s > policy.control_stale_s
                or self.output_age_s > policy.control_stale_s):
            return False
        self.managed = True
        self.lease_deadline = self.logical_clock + policy.ttl_s
        self.publish()
        return True

    def renew_managed(self) -> bool:
        """Edge button renewal: never silently clears a latched trip."""
        policy = canonical_edge_limits()
        if (self.autonomous or self.boot_quarantine or self.lease_tripped
                or not self.connected):
            return False
        if (self.modbus_age_s > policy.control_stale_s
                or self.output_age_s > policy.control_stale_s):
            self.lease_tripped = True
            return False
        if not self.managed and self.rd.fc03(18)[0] != 0:
            return False
        self.managed = True
        self.lease_deadline = self.logical_clock + policy.ttl_s
        self.publish()
        return True

    def disarm_managed(self) -> bool:
        """OFF-only explicit disarm: the only way to clear managed trip."""
        policy = canonical_edge_limits()
        if (self.autonomous or not self.connected
                or self.modbus_age_s > policy.control_stale_s
                or self.output_age_s > policy.control_stale_s
                or self.rd.fc03(18)[0] != 0):
            return False
        self.managed = False
        self.lease_tripped = False
        self.boot_quarantine = False
        self.lease_deadline = None
        self.publish()
        return True

    def enter_autonomous(self) -> bool:
        if (self.managed or self.boot_quarantine or self.lease_tripped
                or self.rd.fc03(18)[0] != 0):
            return False
        self.autonomous = True
        self.publish()
        return True

    def exit_autonomous(self) -> bool:
        if self.rd.fc03(18)[0] != 0:
            return False
        self.autonomous = False
        self.publish()
        return True

    def keypad_output(self, on: bool) -> None:
        if self.managed or (on and not self.autonomous):
            raise RuntimeError("local output denied by ownership")
        self.rd.fc06(18, int(on))
        self.current_a = 1.0 if on else 0.0
        self.publish()

    async def turn_off(self) -> bool:
        self.commands.append("OFF")
        if self.autonomous:
            raise RuntimeError("AUTONOMOUS: bot Output OFF forbidden")
        self.rd.fc06(18, 0)
        self.current_a = 0.0
        self.publish()
        return True

    async def turn_on(self) -> bool:
        self.commands.append("ON")
        if (self.autonomous or not self.managed
                or self.boot_quarantine or self.lease_tripped
                or self.lease_deadline is None
                or self.logical_clock >= self.lease_deadline):
            raise RuntimeError("bot Output ON forbidden")
        self.rd.fc06(18, 1)
        self.current_a = 1.0
        self.publish()
        return True

    async def set_voltage(self, volts: float) -> bool:
        self.commands.append("V")
        if self.autonomous or not self.managed:
            raise RuntimeError("bot voltage write forbidden")
        self.rd.fc06(8, round(volts * 100))
        self.publish()
        return True

    async def set_current(self, amps: float) -> bool:
        self.commands.append("I")
        if self.autonomous or not self.managed:
            raise RuntimeError("bot current write forbidden")
        self.rd.fc06(9, round(amps * 100))
        self.publish()
        return True

    def _meta(self, stamp: float, *, generation: int | None = None) -> dict:
        now = monotonic()
        return {
            "source": "esp_native_api" if self.connected else "unavailable",
            "status": "ok" if self.connected else "stale",
            "native_type": "SensorState",
            "age_s": max(0.0, now - stamp),
            "connection_generation": self.callback_generation if generation is None else generation,
            "subscription_timestamp_monotonic": stamp,
        }

    async def get_native_physical_output_report(self):
        if self.callback_delay_s:
            await asyncio.sleep(self.callback_delay_s)
        return self.rd.fc03(18)[0], self._meta(self.last_callback)

    async def get_native_physical_autonomous_report(self):
        return self.autonomous, {
            **self._meta(self.last_callback),
            "native_type": "BinarySensorState",
        }

    async def get_native_physical_current_report(self):
        return self.current_a, self._meta(self.current_callback)

    async def get_all_live(self):
        return {
            "output_state_code_v2": self.rd.fc03(18)[0],
            "current": self.current_a,
            "set_voltage_readback_v2": self.rd.fc03(8)[0] / 100,
            "set_current_readback_v2": self.rd.fc03(9)[0] / 100,
            "protection_code": self.rd.fc03(16)[0],
            "_meta": {
                "output_state_code_v2": self._meta(self.last_callback),
                "current": self._meta(self.current_callback),
            },
        }


def build_port(esp: VirtualESP, *, quarantine: bool = True) -> ExecutionPort:
    manager = SimpleNamespace(
        edge_autonomous=esp.autonomous,
        hands_off=esp.autonomous,
        release_in_progress=False,
    )
    app = SimpleNamespace(rd_control_mode_manager=manager)
    guard = SessionRecoveryGuard(
        initial_state=RecoveryGuardState(quarantine, "injected D084 incident") if quarantine else None,
        durable=quarantine,
    )
    port = ExecutionPort(esp, guard, app=app)
    port.bind_guard_owner_lock(GuardExecutionOwnerLock())
    return port
