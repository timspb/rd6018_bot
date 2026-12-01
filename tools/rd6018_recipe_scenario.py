"""Bounded, hardware-inert scenario runner around the canonical recipe owner.

All devices are in-memory fixtures. No physical START or command transport.
"""
from __future__ import annotations

import json
import math
import tempfile
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from application.execution_intent.models import SafetyContext
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.recipe_existing_session import advance_in_existing_session
from application.recipe_session_lifecycle import RecipeSession
from runtime.charge.programs.recipe_schema import Recipe
from tools.rd6018_virtual_devices import (
    VirtualClock, VirtualRD6018, VirtualRecipePort, VirtualESPHome,
    VirtualModbus, VirtualHA,
)

SUPPORTED_FAULTS = frozenset({
    "ack_lost", "native_disconnect", "native_freeze", "ha_disconnect",
    "ha_freeze", "ha_wrong_off", "modbus_disconnect", "thermal_trip", "lease_arm",
})


@dataclass(frozen=True)
class Fault:
    at_s: float
    kind: str

    def __post_init__(self) -> None:
        if not math.isfinite(self.at_s) or self.at_s < 0 or self.kind not in SUPPORTED_FAULTS:
            raise ValueError("invalid dry-run fault")


async def simulate_recipe(recipe: Recipe, *, horizon_s: int = 60,
                          tick_s: int = 2, faults: tuple[Fault, ...] = ()) -> dict[str, Any]:
    """Execute the real durable recipe adapter with virtual devices and time.

    A missed ACK or unknown source stops further recipe commands. This function
    never replays pending actions or repairs hardware in the background.
    """
    if type(horizon_s) is not int or type(tick_s) is not int or not (0 <= horizon_s <= 86400 * 7) or not (0 < tick_s <= 3600):
        raise ValueError("invalid scenario horizon or tick")
    if len(faults) > 200 or any(f.at_s > horizon_s or f.at_s % tick_s != 0 for f in faults):
        raise ValueError("fault must coincide with a bounded virtual tick")
    clock = VirtualClock()
    rd = VirtualRD6018(clock=clock)
    esp = VirtualESPHome(clock, rd)
    modbus = VirtualModbus(clock, rd)
    ha = VirtualHA(clock, rd)
    port = VirtualRecipePort(rd)
    session = RecipeSession(recipe, RecipeExecutionIdentity("synthetic-session", "synthetic-trace"))
    host = SimpleNamespace(OVP_OFFSET=0.1, OCP_OFFSET=0.1, _cap_current=lambda current: current)
    pause_native_cursor = None
    schedule: dict[float, list[str]] = {}
    for item in faults:
        schedule.setdefault(item.at_s, []).append(item.kind)
    samples = []
    terminal_reason = "horizon_exhausted"
    with tempfile.TemporaryDirectory(prefix="rd6018-virtual-run-") as directory:
        state_path = Path(directory) / "recipe-runner.json"
        for moment in range(0, horizon_s + 1, tick_s):
            clock.advance(moment - clock.seconds)
            for kind in schedule.get(float(moment), []):
                rd._record("fault_injected", fault_kind=kind)
                if kind == "ack_lost":
                    rd.next_ack_lost = True
                elif kind == "native_disconnect":
                    esp.native_connected = False
                elif kind == "native_freeze":
                    esp.callbacks_frozen = True
                elif kind == "ha_disconnect":
                    ha.connected = False
                elif kind == "ha_freeze":
                    ha.frozen = True
                elif kind == "ha_wrong_off":
                    ha.forced_output_state = 0
                elif kind == "modbus_disconnect":
                    modbus.connected = False
                elif kind == "thermal_trip":
                    rd.inject_temperature(rd.max_temperature_c)
                elif kind == "lease_arm":
                    esp.arm_lease()
            esp.tick()
            try:
                native = esp.heartbeat()
                ha_state = ha.poll()
                modbus_state = modbus.poll()
                if ha_state["output_state_code_v2"] != native["output_state_code_v2"] or modbus_state["output_state_code_v2"] != native["output_state_code_v2"]:
                    terminal_reason = "source_disagreement"
                    break
            except (ConnectionError, TimeoutError, ValueError) as exc:
                terminal_reason = "telemetry_unavailable:" + type(exc).__name__
                break
            if rd.protection_code or esp.safety_tripped:
                terminal_reason = "virtual_protection_trip"
                break
            readings = rd.measurements()
            samples.append({"at_s": clock.seconds, "voltage_v": readings["voltage"],
                            "current_a": readings["current"], "temperature_c": rd.temperature_c,
                            "output_on": rd.output_on})
            try:
                # Production charge_session_tick requires an independent fresh
                # Native SensorState=OFF for every OFF/WAIT recipe tick. Mirror
                # that existing owner precondition, not just the virtual port.
                step = session.state.step
                if step is not None and step.step_index < len(recipe.steps):
                    if recipe.steps[step.step_index]["action"] in {"off", "wait"}:
                        from application.recipe_existing_session import verify_recipe_pause
                        observed = {
                            "output_state_code_v2": native["output_state_code_v2"],
                            "_meta": {"output_state_code_v2": {
                                "source": "esp_native_api",
                                "source_key": "output_state_code_v2",
                                "native_type": "SensorState", "status": "ok",
                                "connection_generation": 1,
                                "subscription_timestamp_monotonic": native["timestamp_s"],
                            }},
                        }
                        pause_native_cursor = verify_recipe_pause(
                            observed, rd.output_on, now_monotonic=clock.seconds,
                            previous=pause_native_cursor)
                session, receipt = await advance_in_existing_session(
                    session, host=host, port=port, now_s=clock.seconds,
                    measurements={"voltage": readings["voltage"], "current": readings["current"],
                                  "temperature": rd.temperature_c},
                    safety_context=SafetyContext(), voltage_ceiling_v=15.5,
                    state_path=state_path)
            except Exception as exc:
                terminal_reason = "recipe_blocked:" + type(exc).__name__
                break
            if receipt is not None and not receipt.verified:
                terminal_reason = "unverified_receipt"
                break
            if session.state.completed:
                terminal_reason = "recipe_completed"
                break
            rd.advance(tick_s)
    return {"schema_version": 1, "synthetic": True, "recipe_id": recipe.recipe_id,
            "recipe_digest": recipe.digest, "completed": session.state.completed,
            "reason": terminal_reason, "end_at_s": clock.seconds,
            "pending_action": session.state.pending.action_id if session.state.pending else None,
            "samples": samples, "events": rd.trace,
            "physical_actuation": False}


def report_json(report: dict[str, Any]) -> str:
    if report.get("synthetic") is not True or report.get("physical_actuation") is not False:
        raise ValueError("not a synthetic dry-run report")
    return json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
