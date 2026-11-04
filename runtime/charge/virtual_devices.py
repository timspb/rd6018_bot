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
    clock: VirtualClock | None = None
    temperature_c: float = 33.0
    max_temperature_c: float = 45.0  # Synthetic test threshold, not hardware policy.
    trace: list[dict] = field(default_factory=list)

    def _record(self, kind: str, **details) -> None:
        self.trace.append({"timestamp_s": self.clock.seconds if self.clock else 0.0,
                           "event": kind, **details})

    def export_trace_json(self) -> str:
        """Return deterministic, immutable-as-text local test evidence; no I/O."""
        import json
        return json.dumps({"schema_version": 1, "synthetic": True,
                           "events": self.trace}, sort_keys=True, separators=(",", ":"))

    def inject_temperature(self, value_c: float) -> None:
        import math
        if not math.isfinite(value_c):
            raise ValueError("invalid virtual temperature")
        self.temperature_c = value_c
        self._record("temperature_sample", temperature_c=value_c)
        if value_c >= self.max_temperature_c and not self.protection_code:
            self.protection_code = 3  # Virtual-only injected thermal trip code.
            self._record("thermal_trip", protection_code=self.protection_code)
            self.disable()

    def measurements(self) -> dict:
        current = self.battery.current_at(self.set_voltage_v, self.set_current_a) if self.output_on and self.connected else 0.0
        voltage = max(self.set_voltage_v, self.battery.open_circuit_v) if current > 0 else 0.0
        battery_voltage = voltage if current > 0 else self.battery.open_circuit_v
        return {"voltage": voltage, "current": current, "power": voltage * current,
                "battery_voltage": battery_voltage, "output_on": self.output_on,
                "protection_code": self.protection_code, "temperature_c": self.temperature_c}

    def advance(self, duration_s: float) -> None:
        if duration_s < 0:
            raise ValueError("negative time")
        self.battery.accepted_ah += self.measurements()["current"] * duration_s / 3600.0

    def set_programming(self, voltage_v: float, current_a: float) -> None:
        if not (0 < voltage_v <= self.ovp_v and 0 < current_a <= self.ocp_a):
            raise ValueError("virtual RD6018 programming outside configured limits")
        self.set_voltage_v, self.set_current_a = voltage_v, current_a
        self.events.append(("set", voltage_v, current_a))
        self._record("set", voltage_v=voltage_v, current_a=current_a)

    def disable(self) -> None:
        self.output_on = False
        self.events.append(("off",))
        self._record("off")

    def enable(self) -> None:
        if not self.connected or self.protection_code:
            raise RuntimeError("virtual RD6018 cannot enable during fault")
        self.output_on = True
        self.events.append(("enable", self.set_voltage_v, self.set_current_a))
        self._record("enable", voltage_v=self.set_voltage_v, current_a=self.set_current_a)


@dataclass
class VirtualESPHome:
    clock: VirtualClock
    rd: VirtualRD6018
    native_connected: bool = True
    lease_armed_until_s: float | None = None
    safety_tripped: bool = False
    callback_epoch_s: float = 0.0
    callbacks_frozen: bool = False
    _last_callback: dict | None = None

    def observed_state(self, max_age_s: float = 20.0) -> dict:
        """Return a prior Native callback only if still within the age budget."""
        if self._last_callback is None:
            raise ConnectionError("no virtual Native callback received")
        age = self.clock.seconds - self._last_callback["timestamp_s"]
        if age < 0 or age > max_age_s:
            raise TimeoutError("virtual Native callback stale")
        return dict(self._last_callback)

    def heartbeat(self) -> dict:
        if not self.native_connected:
            raise ConnectionError("simulated ESPHome Native disconnect")
        if self.callbacks_frozen:
            return self.observed_state()
        self.callback_epoch_s = self.clock.seconds
        snapshot = {"output_state_code_v2": int(self.rd.output_on),
                "output_voltage": self.rd.measurements()["voltage"],
                "output_current": self.rd.measurements()["current"],
                "protection_code": self.rd.protection_code,
                "lease_armed": self.lease_armed_until_s is not None and self.clock.seconds < self.lease_armed_until_s,
                "safety_tripped": self.safety_tripped, "timestamp_s": self.callback_epoch_s,
                "temperature_c": self.rd.temperature_c}
        self._last_callback = snapshot
        return dict(snapshot)

    def arm_lease(self, seconds: float = 900.0) -> None:
        if seconds != 900.0:
            raise ValueError("canonical safety lease is 900s")
        self.lease_armed_until_s = self.clock.seconds + seconds
        self.rd._record("lease_armed", expires_at_s=self.lease_armed_until_s)

    def tick(self) -> None:
        if self.lease_armed_until_s is not None and self.clock.seconds >= self.lease_armed_until_s:
            self.safety_tripped = True
            self.rd._record("lease_expired")
            self.rd.disable()
            self.lease_armed_until_s = None


@dataclass
class VirtualModbus:
    """Simulated register snapshot with independent transport/freshness failure."""
    clock: VirtualClock
    rd: VirtualRD6018
    connected: bool = True
    _last: dict | None = None

    def poll(self) -> dict:
        if not self.connected:
            raise ConnectionError("simulated Modbus connection lost")
        self._last = {"timestamp_s": self.clock.seconds,
                      "output_state_code_v2": int(self.rd.output_on),
                      "protection_code": self.rd.protection_code,
                      "voltage": self.rd.measurements()["voltage"],
                      "current": self.rd.measurements()["current"]}
        return dict(self._last)

    def last_known(self, max_age_s: float = 20.0) -> dict:
        if self._last is None:
            raise ConnectionError("no Modbus register sample")
        age = self.clock.seconds - self._last["timestamp_s"]
        if age < 0 or age > max_age_s:
            raise TimeoutError("simulated Modbus sample stale")
        return dict(self._last)


@dataclass
class VirtualHA:
    """Independently delayed HA view; never treated as authoritative alone."""
    clock: VirtualClock
    rd: VirtualRD6018
    connected: bool = True
    frozen: bool = False
    forced_output_state: int | None = None
    _last: dict | None = None

    def poll(self) -> dict:
        if not self.connected:
            raise ConnectionError("simulated HA REST unavailable")
        if self.frozen:
            return self.last_known()
        state = int(self.rd.output_on) if self.forced_output_state is None else self.forced_output_state
        if state not in (0, 1):
            raise ValueError("invalid virtual HA output-state code")
        self._last = {"timestamp_s": self.clock.seconds,
                      "output_state_code_v2": state,
                      "voltage": self.rd.measurements()["voltage"],
                      "current": self.rd.measurements()["current"]}
        return dict(self._last)

    def last_known(self, max_age_s: float = 20.0) -> dict:
        if self._last is None:
            raise ConnectionError("no virtual HA snapshot")
        age = self.clock.seconds - self._last["timestamp_s"]
        if age < 0 or age > max_age_s:
            raise TimeoutError("simulated HA state stale")
        return dict(self._last)

    def compare_native(self, native: dict) -> bool:
        """Comparison only: disagreement never creates an OFF or ON command."""
        ha = self.last_known()
        return ha["output_state_code_v2"] == native["output_state_code_v2"]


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
            self.rd._record("ack_lost")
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
