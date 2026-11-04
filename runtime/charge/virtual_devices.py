"""Hardware-inert RD6018/ESPHome fixtures for deterministic recipe dry runs.

No HA client, native API, Modbus transport, real port or secrets may be imported here.
The battery model is synthetic; it must not be used as a charge safety oracle.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace


@dataclass
class VirtualClock:
    seconds: float = 0.0

    def advance(self, duration_s: float) -> None:
        if not 0 <= duration_s <= 86400 * 30:
            raise ValueError("virtual time step out of range")
        self.seconds += duration_s


@dataclass
class VirtualBattery:
    open_circuit_v: float = 12.7
    internal_resistance_ohm: float = 0.12
    capacity_ah: float = 72.0
    accepted_ah: float = 0.0

    def __post_init__(self) -> None:
        if self.internal_resistance_ohm <= 0 or self.capacity_ah <= 0:
            raise ValueError("positive resistance and capacity required")

    def current_at(self, set_v: float, current_limit_a: float) -> float:
        return min(max(current_limit_a, 0.0), max(0.0, (set_v - self.open_circuit_v) / self.internal_resistance_ohm))


@dataclass
class VirtualRD6018:
    battery: VirtualBattery = field(default_factory=VirtualBattery)
    output_on: bool = True
    set_voltage_v: float = 14.6
    set_current_a: float = 1.0
    ovp_v: float = 16.7
    ocp_a: float = 12.0
    protection_code: int = 0
    connected: bool = True
    events: list[tuple] = field(default_factory=list)
    next_ack_lost: bool = False

    def measurements(self) -> dict:
        current = self.battery.current_at(self.set_voltage_v, self.set_current_a) if self.output_on and self.connected else 0.0
        voltage = max(self.set_voltage_v, self.battery.open_circuit_v) if current > 0 else 0.0
        battery_voltage = voltage if current > 0 else self.battery.open_circuit_v
        return {"voltage": voltage, "current": current, "power": voltage * current,
                "battery_voltage": battery_voltage, "output_on": self.output_on,
                "protection_code": self.protection_code}

    def advance(self, duration_s: float) -> None:
        if duration_s < 0:
            raise ValueError("negative time")
        self.battery.accepted_ah += self.measurements()["current"] * duration_s / 3600.0

    def set_programming(self, voltage_v: float, current_a: float) -> None:
        if not (0 < voltage_v <= self.ovp_v and 0 < current_a <= self.ocp_a):
            raise ValueError("virtual RD6018 programming outside configured limits")
        self.set_voltage_v, self.set_current_a = voltage_v, current_a
        self.events.append(("set", voltage_v, current_a))

    def disable(self) -> None:
        self.output_on = False
        self.events.append(("off",))

    def enable(self) -> None:
        if not self.connected or self.protection_code:
            raise RuntimeError("virtual RD6018 cannot enable during fault")
        self.output_on = True
        self.events.append(("enable", self.set_voltage_v, self.set_current_a))


@dataclass
class VirtualESPHome:
    clock: VirtualClock
    rd: VirtualRD6018
    native_connected: bool = True
    lease_armed_until_s: float | None = None
    safety_tripped: bool = False
    callback_epoch_s: float = 0.0

    def heartbeat(self) -> dict:
        if not self.native_connected:
            raise ConnectionError("simulated ESPHome Native disconnect")
        self.callback_epoch_s = self.clock.seconds
        return {"output_state_code_v2": int(self.rd.output_on),
                "output_voltage": self.rd.measurements()["voltage"],
                "output_current": self.rd.measurements()["current"],
                "protection_code": self.rd.protection_code,
                "lease_armed": self.lease_armed_until_s is not None and self.clock.seconds < self.lease_armed_until_s,
                "safety_tripped": self.safety_tripped, "timestamp_s": self.callback_epoch_s}

    def arm_lease(self, seconds: float = 900.0) -> None:
        if seconds != 900.0:
            raise ValueError("canonical safety lease is 900s")
        self.lease_armed_until_s = self.clock.seconds + seconds

    def tick(self) -> None:
        if self.lease_armed_until_s is not None and self.clock.seconds >= self.lease_armed_until_s:
            self.safety_tripped = True
            self.rd.disable()
            self.lease_armed_until_s = None


class VirtualRecipePort:
    """Existing recipe adapter contract, backed exclusively by in-memory objects."""
    guarded_restore_activated_off = False

    def __init__(self, rd: VirtualRD6018):
        self.rd = rd
        self.execution_owner = self

    def _receipt(self):
        # The virtual action occurred, but its acknowledgment may be lost.
        if self.rd.next_ack_lost:
            self.rd.next_ack_lost = False
            return SimpleNamespace(accepted=False, verified=False)
        return SimpleNamespace(accepted=True, verified=True)

    async def get_all_live(self) -> dict:
        return {"switch": "on" if self.rd.output_on else "off", **self.rd.measurements()}

    async def apply_intent(self, intent, **kwargs):
        self.rd.set_programming(intent.requested_voltage_v, intent.requested_current_a)
        return self._receipt()

    async def enable(self, intent, *, ovp_v, ocp_a, recipe_voltage_ceiling_v, **kwargs):
        if intent.requested_voltage_v > recipe_voltage_ceiling_v:
            return SimpleNamespace(accepted=False, verified=False)
        self.rd.ovp_v, self.rd.ocp_a = ovp_v, ocp_a
        self.rd.set_programming(intent.requested_voltage_v, intent.requested_current_a)
        self.rd.enable()
        return self._receipt()

    async def disable(self, intent, **kwargs):
        self.rd.disable()
        return self._receipt()
