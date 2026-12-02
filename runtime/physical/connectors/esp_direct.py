from __future__ import annotations

from typing import Any

from runtime.config import ConfigBundle
from runtime.output.bridge import HardwareCapability, HardwareSnapshot
from runtime.physical.transports import ESPHomeTransport

from .base import IndependentPhysicalConnector


class ESPDirectConnector(IndependentPhysicalConnector):
    name = "esp_direct"

    def __init__(self, config: ConfigBundle):
        self.transport = ESPHomeTransport(config.transports["esp128"], config.rd)

    async def discover(self) -> Any:
        return await self.transport.discover()

    async def health_check(self) -> dict[str, Any]:
        return await self.transport.health_check()

    async def get_snapshot(self) -> HardwareSnapshot:
        return await self.transport.get_snapshot()

    async def read_snapshot(self) -> HardwareSnapshot:
        return await self.transport.get_snapshot()

    async def get_all_live(self) -> dict[str, Any]:
        return await self.transport.get_live_values()

    async def get_state(self, entity_id: str):
        """Read an edge entity directly from the ESPHome native state stream."""
        return await self.transport.get_entity_state(entity_id)

    async def get_physical_output_report(self) -> tuple[Any, dict[str, Any]]:
        """Expose the read-only native ESPHome SensorState output report."""
        return await self.transport.get_physical_output_report()

    async def get_physical_current_report(self) -> tuple[Any, dict[str, Any]]:
        """Expose direct Native R11 measurement; never issue an actuator call."""
        return await self.transport.get_physical_current_report()

    async def get_physical_autonomous_report(self) -> tuple[Any, dict[str, Any]]:
        return await self.transport.get_physical_autonomous_report()

    async def get_finish_watchdog_native(self):
        """Existing ESP transport's read-only edge FINISH state."""
        return await self.transport.get_finish_watchdog_native()

    async def dispatch_finish_watchdog_action(
        self, *, action: str, request_id: str, budget_ms: int | None = None,
    ):
        """Delegate to the original ESP Native connector, never a new writer."""
        return await self.transport.dispatch_finish_watchdog_action(
            action=action, request_id=request_id, budget_ms=budget_ms)

    def get_post_on_native_phase(self, receipt: Any) -> dict[str, Any]:
        """Read cached callbacks from this connector's existing Native client."""
        return self.transport.get_post_on_native_phase(receipt)

    async def press_button(self, entity_id: str) -> bool:
        """Invoke an explicitly mapped edge button through native API."""
        return await self.transport.press_button(entity_id)

    async def disable_output(self) -> None:
        await self.transport.disable_output()

    async def disable_output_with_receipt(self):
        """Return the exact AD051 terminal receipt for this OFF request."""
        return await self.transport.command_output_with_receipt(False)

    @property
    def native_connection_generation(self) -> int:
        return self.transport._native_connection_generation

    async def _set_number(self, key: str, value: float) -> None:
        wanted = self.transport.config.entities.get(key)
        entity = next((item for item in self.transport.entities if item.object_id == wanted), None)
        if entity is None or self.transport.client is None:
            raise RuntimeError(f"ESPHome numeric control entity is not available: {key}")
        self.transport.client.number_command(int(entity.key), float(value), int(entity.device_id))

    async def set_voltage(self, value: float) -> None:
        await self._set_number("control_voltage", value)

    async def set_current(self, value: float) -> None:
        await self._set_number("control_current", value)

    async def verify_output_command_contract(self) -> None:
        await self.transport.verify_output_command_contract()

    async def enable_output(self) -> None:
        await self.transport.command_output(True)

    async def get_capabilities(self) -> HardwareCapability:
        return await self.transport.get_capabilities()

    async def close(self) -> None:
        await self.transport.close()
