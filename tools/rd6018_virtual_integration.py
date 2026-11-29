"""Offline RD6018 integration probes for current Python owners and ESPHome contracts.

This module never imports a live transport or production composition root. Python
policy probes use the real domain owners and a safe fake sink; edge behavior is a
small, explicitly contract-only model checked against the current YAML text.
It is not ESPHome firmware emulation or physical acceptance.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDGE_SOURCE = ROOT / "esphome" / "rd6018.yaml"
LEASE_SOURCE = ROOT / "esphome" / "packages" / "rd6018_safety_lease.yaml"
INTRINSIC_SOURCE = ROOT / "esphome" / "packages" / "rd6018_intrinsic_safety.yaml"
TELEMETRY_SOURCE = ROOT / "esphome" / "packages" / "rd6018_telemetry_v2.yaml"
ADOPTION_SOURCE = ROOT / "esphome" / "packages" / "rd6018_live_adoption.yaml"
ESP_NATIVE_SOURCE = ROOT / "runtime" / "physical" / "transports" / "esp128.py"
ESP_DIRECT_SOURCE = ROOT / "runtime" / "physical" / "connectors" / "esp_direct.py"
SAFE_FAKE_MAX_V = 15.5


@dataclass(frozen=True)
class Scenario:
    name: str
    tier: str
    coverage: str
    source_owner: str
    limitation: str = ""


SCENARIOS = (
    Scenario("auto_main_mix", "production-policy", "actual", "runtime.charge.strategy.base / main / mix"),
    Scenario("manual_main_mix", "owner-contract", "untested-here", "application.manual_* + manual_mode", "No complete production bot orchestration is started offline."),
    Scenario("agm", "production-policy", "actual", "runtime.charge.profiles.recipe.factory_recipe"),
    Scenario("efb", "production-policy", "actual", "runtime.charge.profiles.recipe.factory_recipe"),
    Scenario("ca_ca", "production-policy", "actual", "runtime.charge.profiles.recipe.factory_recipe"),
    Scenario("diagnostic", "owner-contract", "untested-here", "diagnostic owners", "No production composition is instantiated."),
    Scenario("recovery", "production-policy", "untested-here", "runtime.charge.strategy.recovery", "Owner identified; no recovery transition driven here."),
    Scenario("desulfation", "existing-test-reference", "untested-here", "charge_controller / desulfation owners", "Dedicated current-owner cohort remains separate."),
    Scenario("pause_resume", "owner-contract", "untested-here", "runtime.charge.session", "Production session lifecycle not driven in this harness."),
    Scenario("off_stop", "owner-contract", "untested-here", "application stop / execution owners", "No output actuator or bot process is invoked."),
    Scenario("hands_off_autonomous", "esp-yaml-contract", "contract-only", "rd6018_safety_lease.yaml"),
    Scenario("restart_start_pending", "existing-test-reference", "untested-here", "startup recovery / start transaction owners", "Covered by separate focused acceptance suites, not driven here."),
    Scenario("lost_ack", "esp-yaml-contract", "contract-only", "lease generation and Python acknowledgement owners", "Model does not execute ESPHome callbacks."),
    Scenario("stale_readback", "esp-yaml-contract", "contract-only", "rd6018_safety_lease.yaml freshness guards"),
    Scenario("programming_failure", "existing-test-reference", "untested-here", "ExecutionPort / start transaction", "No real programming transport is exercised."),
    Scenario("trip", "esp-yaml-contract", "contract-only", "intrinsic safety + managed lease YAML"),
    Scenario("lease_expiry", "esp-yaml-contract", "contract-only", "rd6018_safety_lease.yaml"),
    Scenario("reboot", "esp-yaml-contract", "contract-only", "rd6018.yaml + safety lease persistence", "No firmware image or reboot runtime is available."),
)


def scenario_matrix() -> tuple[Scenario, ...]:
    """Traceable full request matrix; coverage labels are deliberately explicit."""
    return SCENARIOS


def _read(path: Path) -> str:
    if not path.is_file():
        raise AssertionError(f"required current ESPHome source missing: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


def assert_current_edge_contract() -> dict[str, str]:
    """Fail closed when required YAML package wiring/markers drift or disappear."""
    edge, lease = _read(EDGE_SOURCE), _read(LEASE_SOURCE)
    intrinsic, telemetry, adoption = map(_read, (INTRINSIC_SOURCE, TELEMETRY_SOURCE, ADOPTION_SOURCE))
    native, direct = _read(ESP_NATIVE_SOURCE), _read(ESP_DIRECT_SOURCE)
    required = {
        "packages": all(name in edge for name in (
            "packages/rd6018_safety_lease.yaml", "packages/rd6018_telemetry_v2.yaml",
            "packages/rd6018_intrinsic_safety.yaml", "packages/rd6018_live_adoption.yaml")),
        "r18_single_owner": "sole R18 writer" in edge and "rd6018_output_public" in edge,
        "lease_900_seconds": 'rd6018_safety_lease_ttl_ms: "900000"' in lease,
        "renew_generation": "id(rd6018_safety_generation)++;" in lease,
        "renew_requires_fresh_control": "if (!control_fresh)" in lease,
        "autonomous_off_only": "if (id(rd6018_safety_output_on_readback)) return;" in lease,
        "managed_expiry_contains_output": "switch.turn_off: rd6018_output_public" in lease,
        "intrinsic_r16_nonzero": "((uint16_t) protection) != 0U" in intrinsic and "switch.turn_off: rd6018_output_public" in intrinsic,
        "r16_probe": "address: 16" in adoption and "rd6018_safety_protection_code" in adoption,
        "callback_readbacks": all(token in telemetry for token in (
            "rd6018_set_voltage_readback_v2", "rd6018_set_current_readback_v2",
            "rd6018_output_state_code_v2", "rd6018_protection_status_code")),
        "r16_r17_r18_register_map": all(token in telemetry for token in (
            "id: rd6018_protection_status_code\n", "address: 16", "id: rd6018_regulation_mode_code",
            "address: 17", "id: rd6018_output_state_code_v2", "address: 18")),
        "setpoint_readbacks_are_sensors": all(token in telemetry for token in (
            "id: rd6018_set_voltage_readback_v2", "address: 8", "id: rd6018_set_current_readback_v2",
            "address: 9", "platform: modbus_controller")),
        "boot_autonomous_exception_and_managed_quarantine": all(token in lease for token in (
            "if (autonomous && !managed)", "id(rd6018_safety_boot_quarantine) = true;",
            "if (managed) {", "id(rd6018_safety_lease_tripped) = true;")),
        "native_sensor_callback_types_and_source_fields": all(token in native for token in (
            '"SensorState": "SensorInfo"', '"NumberState": "NumberInfo"',
            '"BinarySensorState": "BinarySensorInfo"',
            '"output_state_code_v2": "output_state"',
            '"set_voltage_readback_v2": "configured_voltage"',
            '"set_current_readback_v2": "configured_current"')),
        "direct_native_sensor_type_and_age_guard": all(token in direct for token in (
            'native_type != "SensorState"', "subscription_timestamp_monotonic", '"source": "esp_native_api"')),
    }
    failed = [name for name, present in required.items() if not present]
    if failed:
        raise AssertionError("current ESPHome source contract mismatch: " + ", ".join(failed))
    return {name: "present" for name in required}


class SafeFakePort:
    """Sink for policy intents; accepts only safe fake V/I and never has an ON call."""
    def __init__(self, voltage_cap_v: float = SAFE_FAKE_MAX_V) -> None:
        self.voltage_cap_v = float(voltage_cap_v)
        self.writes: list[tuple[str, float]] = []

    def program_intent(self, voltage_v: float | None, current_a: float | None) -> bool:
        if voltage_v is None or current_a is None:
            return False
        if voltage_v > self.voltage_cap_v or voltage_v <= 0 or current_a <= 0:
            return False
        self.writes.extend((("voltage", float(voltage_v)), ("current", float(current_a))))
        return True


@dataclass
class EdgeModel:
    """Tiny contract model, not a firmware interpreter."""
    output_on: bool = False
    managed: bool = False
    autonomous: bool = False
    tripped: bool = False
    quarantine: bool = False
    telemetry_fresh: bool = True
    output_fresh: bool = True
    protection_code: int = 0
    generation: int = 0
    lease_started_s: float | None = None

    def renew(self, now_s: float) -> bool:
        if self.autonomous or self.quarantine or self.tripped or not (self.telemetry_fresh and self.output_fresh):
            if not (self.telemetry_fresh and self.output_fresh):
                self.tripped = True
            return False
        if not self.managed and self.output_on:
            return False
        self.managed = True
        self.lease_started_s = now_s
        self.generation += 1
        return True

    def enter_autonomous(self) -> bool:
        if self.managed or self.autonomous or self.tripped or self.quarantine or self.output_on or not (self.telemetry_fresh and self.output_fresh):
            return False
        self.autonomous = True
        self.generation += 1
        return True

    def exit_autonomous(self) -> bool:
        if not self.autonomous or self.managed or self.tripped or self.quarantine or self.output_on or not (self.telemetry_fresh and self.output_fresh):
            return False
        self.autonomous = False
        self.generation += 1
        return True

    def tick(self, now_s: float) -> None:
        # Mirror the periodic ESPHome boot-quarantine OFF branch. Without this,
        # the fake would incorrectly claim a local keypad ON survives reboot
        # in the default non-autonomous firmware mode.
        if self.quarantine:
            # The quarantine can clear only from a *previously observed*
            # fresh OFF readback. Sending an OFF now is not its acknowledgement.
            off_readback_before_tick = not self.output_on
            self.output_on = False
            if (not self.autonomous and self.telemetry_fresh
                    and self.output_fresh and off_readback_before_tick):
                self.quarantine = False
        if self.protection_code != 0:
            self.output_on = False
            if self.managed:
                self.tripped = True
        if self.managed and (not self.telemetry_fresh or not self.output_fresh or self.lease_started_s is None or now_s - self.lease_started_s >= 900):
            self.tripped = True
            self.output_on = False

    def reboot(self) -> None:
        """Contract-only boot transition, driven by the current YAML branch."""
        if self.autonomous and not self.managed:
            self.quarantine = False
            self.tripped = False
            self.lease_started_s = None
            return
        self.quarantine = True
        if self.managed:
            self.tripped = True


def policy_probe(chemistry: str) -> dict[str, object]:
    """Call actual current factory and strategy policy owners with safe evidence."""
    from runtime.charge.measurements import Measurements
    from runtime.charge.profiles.recipe import factory_recipe
    from runtime.charge.strategy import StrategyRuntimeState

    factory = factory_recipe(chemistry)
    recipe = factory.recipe
    state = StrategyRuntimeState()
    strategy = __import__("runtime.charge.strategy.base", fromlist=["ChargeStrategy"]).ChargeStrategy(
        factory.to_battery_profile(60.0), recipe,
    )
    main = strategy.evaluate(state, Measurements(voltage=14.0, current=2.0, temperature=25.0, time=1.0))
    port = SafeFakePort()
    main_accepted = port.program_intent(main.target_voltage, main.target_current)
    # Probe actual MIX selection but intentionally do not pass high-voltage intent
    # to a fake actuator. Its owner is inspected for chemistry target and capped sink.
    mix = strategy.evaluate(
        state, Measurements(voltage=15.0, current=0.4, temperature=25.0, time=2.0),
        mix_mode="CV",
    )
    mix_target = mix.target_voltage
    mix_safe = port.program_intent(mix.target_voltage, mix.target_current)
    return {
        "chemistry": factory.chemistry.value,
        "main_stage": main.next_stage,
        "main_intent_voltage_v": main.target_voltage,
        "main_safe_sink_accepted": main_accepted,
        "mix_policy_voltage_v": mix_target,
        "mix_safe_sink_accepted": mix_safe,
        "writes": tuple(port.writes),
    }

