"""Opt-in, bounded MAIN physical smoke through the existing production START owner.

No generic commands or setpoint arguments are accepted. The START preflight must
project <=1 A and <=14.4 V; otherwise the smoke refuses physical activation.
The existing ExecutionPort owns verified OFF, including on unsuccessful START.
"""
from __future__ import annotations

import asyncio
import os
import sys
from typing import Any

from application.intents import OperatorIntent, OperatorIntentKind
from application.execution_port import get_or_create_execution_port
from pb_domain import ChargeIntent, BatteryCondition
from physical_test_control import PhysicalTestControl, PhysicalTestControlError, _json_value
from rd6018_telemetry import finite_float

OP = "main_smoke_1a"
MAX_CURRENT_A = 1.0
MAX_VOLTAGE_V = 14.4
HOLD_S = 8.0
MAX_CYCLE_S = 45.0
RECIPE_NAME = "leoch72_main_1a_smoke"
RECIPE_VERSION = 1
RECIPE_SHA256 = "e20743382075ffb41bba80c3027988bbf32359882de6e171daade4d6199fa2ab"


class MainSmokeExtension:
    def __init__(self, app: Any, control: PhysicalTestControl) -> None:
        self.app, self.control = app, control
        self.previous_dispatch = control.dispatch
        self._running = False

    def _intent(self) -> OperatorIntent:
        return OperatorIntent(
            OperatorIntentKind.START_CHARGE, "physical_test", "local_acceptance",
            {"profile": "Ca/Ca", "capacity_ah": 72.0,
             "battery_id": "Leoch_72Ah", "battery_identity": None,
             "intent": ChargeIntent.NORMAL,
             "condition": BatteryCondition.UNKNOWN,
             "native_recipe_name": RECIPE_NAME,
             "native_recipe_version": RECIPE_VERSION},
        )

    def _native_target(self, temp_c: float) -> tuple[float, float]:
        """Bind actual fixed native draft and compute the production MAIN target."""
        from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
        from runtime.charge.programs.native_recipe_session import select_native_recipe_version
        from production_controller import create_production_charge_host

        catalog = getattr(self.app, "_user_recipe_catalog", None)
        library = getattr(catalog, "library", None)
        if library is None:
            raise PhysicalTestControlError("production recipe catalog unavailable")
        store = NativeRecipeDraftLibrary(library.root.parent / "native_recipe_drafts")
        selection = select_native_recipe_version(
            store, RECIPE_NAME, RECIPE_VERSION,
            profile="Ca/Ca", intent=ChargeIntent.NORMAL,
        )
        if selection.content_sha256 != RECIPE_SHA256:
            raise PhysicalTestControlError("untrusted fixed MAIN smoke recipe")
        host = create_production_charge_host(object())
        host.start("Ca/Ca", 72)
        host._v2_intent = ChargeIntent.NORMAL
        host._native_recipe_session_selection = selection
        voltage, current = host._main_target(temp_c)
        if (not 0 < float(voltage) <= MAX_VOLTAGE_V + 0.001
                or not 0 < float(current) <= MAX_CURRENT_A + 0.001):
            raise PhysicalTestControlError("pinned native MAIN target exceeds smoke envelope")
        return float(voltage), float(current)

    async def _arm_watchdog(self):
        """Connect to a separately activated systemd OFF owner; no local child."""
        reader, writer = await asyncio.wait_for(
            asyncio.open_unix_connection("/run/rd6018-main-smoke/acceptance.sock"), timeout=5.0)
        try:
            writer.write(b"ARM\n")
            await writer.drain()
            ready = await asyncio.wait_for(reader.readline(), timeout=20.0)
            if ready != b"READY\n":
                raise PhysicalTestControlError("independent systemd STOP did not prove initial OFF")
            return reader, writer
        except BaseException:
            writer.close()
            raise

    async def _finish_watchdog(self, connection) -> None:
        """FINISHED asks the independent systemd service to prove final OFF."""
        reader, writer = connection
        try:
            writer.write(b"FINISHED\n")
            await writer.drain()
            line = await asyncio.wait_for(reader.readline(), timeout=20.0)
            if line != b"STOP_RESULT finished 1\n":
                raise PhysicalTestControlError("independent systemd OFF not proven")
        finally:
            writer.close()
            await writer.wait_closed()

    async def _off(self) -> None:
        port = get_or_create_execution_port(self.app)
        if not await port.request_verified_off():
            raise PhysicalTestControlError("canonical verified OFF failed")
        controller = getattr(self.app, "charge_controller", None)
        if controller is not None and bool(getattr(controller, "is_active", False)):
            controller.stop(clear_session=True)
        after = await self.control._raw_live()
        if not self.control._is_off(after):
            raise PhysicalTestControlError("R18 OFF not confirmed after STOP")
        lease = await self.control._lease_state()
        if bool(lease.armed):
            raise PhysicalTestControlError("edge lease remained armed after STOP")

    async def _cycle(self) -> dict[str, Any]:
        if self._running:
            raise PhysicalTestControlError("physical MAIN smoke already running")
        route = getattr(self.app, "_v3_production_start_route", None)
        if route is None:
            raise PhysicalTestControlError("production START route absent")
        preflight = getattr(route, "preflight", None)
        if preflight is None:
            raise PhysicalTestControlError("production preflight absent")
        intent = self._intent()
        req = route._request_from_intent(intent)
        decision = await preflight.evaluate(req)
        if not decision.allowed:
            raise PhysicalTestControlError("START preflight denied: " + ",".join(decision.reasons))
        target = decision.target_preview
        if target is None or target.stage != "MAIN":
            raise PhysicalTestControlError("MAIN smoke cannot start in PREP/unknown stage")
        before = await self.control._raw_live()
        battery = finite_float(before.get("battery_voltage"))
        temp = finite_float(before.get("temp_ext"))
        if battery is None or battery < 12.0 or temp is None:
            raise PhysicalTestControlError("battery reference or temperature unavailable")
        # Normal recipe projects 7.2 A, but this fixed request selects a
        # pinned native MAIN copy. Prove that exact copy's real target before ON.
        self._native_target(temp)
        if not self.control._is_off(before) or int(float(before.get("protection_code", -1))) != 0:
            raise PhysicalTestControlError("initial OFF/protection preflight failed")
        lease = await self.control._lease_state()
        if bool(lease.armed) or bool(lease.tripped) or bool(lease.boot_quarantine):
            raise PhysicalTestControlError("initial lease not clean")
        self._running = True
        watchdog = None
        issued = False
        samples: list[dict[str, Any]] = []
        try:
            watchdog = await self._arm_watchdog()
            # Even a failed/ambiguous physical START must be contained by STOP.
            issued = True
            result = await asyncio.wait_for(route.submit(intent), timeout=MAX_CYCLE_S - HOLD_S)
            if not result.accepted:
                raise PhysicalTestControlError("START denied: " + str(result.reason))
            end = asyncio.get_running_loop().time() + HOLD_S
            while asyncio.get_running_loop().time() < end:
                live = await self.control._raw_live()
                edge = await self.control._lease_state()
                if not self.control._is_on(live) or int(float(live.get("protection_code", -1))) != 0:
                    raise PhysicalTestControlError("Output/protection lost during MAIN smoke")
                if not bool(edge.armed) or bool(edge.tripped):
                    raise PhysicalTestControlError("edge lease lost during MAIN smoke")
                measured_i = finite_float(live.get("current"))
                measured_v = finite_float(live.get("voltage"))
                if (measured_i is None or measured_v is None
                        or measured_i < -0.01 or measured_i > MAX_CURRENT_A + 0.1
                        or measured_v < -0.01 or measured_v > MAX_VOLTAGE_V + 0.1):
                    raise PhysicalTestControlError("measured electrical smoke envelope exceeded/unavailable")
                samples.append({
                    "output": live.get("output_state_code_v2"),
                    "voltage": live.get("voltage"),
                    "current": live.get("current"),
                    "protection": live.get("protection_code"),
                    "lease_generation": edge.generation,
                })
                await asyncio.sleep(1.0)
            return {"started": True, "samples": samples, "stop": "verified"}
        finally:
            try:
                if issued:
                    await asyncio.shield(self._off())
            finally:
                try:
                    if watchdog is not None:
                        await asyncio.shield(self._finish_watchdog(watchdog))
                finally:
                    self._running = False

    async def dispatch(self, request: Any) -> dict[str, Any]:
        if not isinstance(request, dict) or request.get("op") != OP:
            return await self.previous_dispatch(request)
        try:
            self.control._require_fields(request, {"op"})
            async with self.control._operation_lock:
                value = await asyncio.wait_for(self._cycle(), timeout=MAX_CYCLE_S + 5.0)
            return {"ok": True, "operation": OP, "result": _json_value(value)}
        except (PhysicalTestControlError, TypeError, ValueError, RuntimeError, OSError, asyncio.TimeoutError) as exc:
            return self.control._error(str(exc))


def install_main_smoke(app: Any, control: PhysicalTestControl) -> MainSmokeExtension:
    extension = MainSmokeExtension(app, control)
    control.dispatch = extension.dispatch
    app.physical_main_smoke = extension
    return extension
