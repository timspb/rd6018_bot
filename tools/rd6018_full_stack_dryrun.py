"""Deterministic Modbus/Native behavioral emulator for RD6018 dry-run.

This executes real Python ExecutionPort and D084 clearance code against a modeled
ESP control plane. It is not the ESP8266 firmware binary or physical RD6018.
No network, real device, or production control transport is imported.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from time import monotonic
from types import SimpleNamespace

from application.execution_port import ExecutionPort
from application.guard_execution_owner_lock import GuardExecutionOwnerLock
from application.session_recovery_guard import SessionRecoveryGuard, RecoveryGuardState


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

    def connect(self) -> None:
        self.connected = True
        self.generation += 1
        self.publish()

    def disconnect(self) -> None:
        self.connected = False

    def reboot(self) -> None:
        self.generation += 1
        self.connected = True
        if not self.autonomous:
            self.managed = False
            self.rd.fc06(18, 0)
            self.current_a = 0.0
        self.publish()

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
        self.managed = False
        self.generation += 1
        self.connected = True
        self.publish()

    def tick(self, delta_s: float) -> None:
        self.logical_clock += delta_s
        # Mirror current canonical ESPHome intrinsic-safety policy: R16=1
        # (OVP) and R16=2 (OCP) are observable status, NOT extra software
        # OFF causes. R16=3 OPP and unknown nonzero remain intrinsic OFF.
        if self.rd.fc03(16)[0] not in (0, 1, 2):
            self.rd.fc06(18, 0)
            self.current_a = 0.0
        if self.managed and (self.lease_deadline is None or self.logical_clock >= self.lease_deadline):
            self.managed = False
            self.rd.fc06(18, 0)
            self.current_a = 0.0
        self.publish()

    def arm_managed(self) -> bool:
        if self.autonomous or self.rd.fc03(18)[0] != 0:
            return False
        self.managed = True
        self.lease_deadline = self.logical_clock + 900.0
        self.publish()
        return True

    def renew_managed(self) -> bool:
        """Model explicit validated edge lease renewal; TTL remains 900s."""
        # Current ESP lease renew checks managed ownership and actual
        # control freshness, not a software OVP/OCP veto. Intrinsic fault
        # shutdown has its own independent edge owner.
        if (not self.managed or self.autonomous or not self.connected
                or self.modbus_age_s > 20.0):
            return False
        self.lease_deadline = self.logical_clock + 900.0
        self.publish()
        return True

    def enter_autonomous(self) -> bool:
        if self.managed or self.rd.fc03(18)[0] != 0:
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
        if self.autonomous or not self.managed:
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
