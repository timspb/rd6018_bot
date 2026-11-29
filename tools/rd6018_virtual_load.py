"""Hardware-inert optional-load provider for contract tests, not a BOT owner."""
from __future__ import annotations

from dataclasses import dataclass, replace

from runtime.physical.transports.load_contract import LoadCapabilities, LoadObservation


@dataclass
class VirtualLoadProvider:
    capabilities: LoadCapabilities | None
    observation: LoadObservation
    connected: bool = True

    async def discover(self) -> LoadCapabilities | None:
        return self.capabilities if self.connected else None

    async def read_snapshot(self) -> LoadObservation:
        if not self.connected:
            raise ConnectionError("synthetic load disconnected")
        return self.observation

    def inject(self, **changes) -> None:
        """Supply synthetic data; never calculate a physical safety verdict."""
        self.observation = replace(self.observation, **changes)
