"""BW600 physical assembly envelope, NOT a developer-selected trial cap.

The model is 150 W per power module, not 5 A / 60 W. This records the
installed hardware, and must come from the original physically reviewed
owner (not a user-settable Telegram input or a label saying 'BW600').
Manufacturer lists 30 A with one 150 W Host, 50 A with 2-4 modules.
The actual load can achieve less at low input voltage and due to wiring,
cooling and calibration. An accepted module count is not safety acceptance.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class BW600Assembly:
    module_count: int
    original_physical_reference: str

    def __post_init__(self):
        if type(self.module_count) is not int or not 1 <= self.module_count <= 4:
            raise ValueError("supported_150_to_600W_module_count_required")
        if (not isinstance(self.original_physical_reference, str)
                or not self.original_physical_reference.strip()
                or self.original_physical_reference.startswith("provisional:")):
            raise ValueError("original_physical_assembly_evidence_required")

    @property
    def maximum_power_w(self) -> int:
        return 150 * self.module_count

    @property
    def maximum_current_a(self) -> int:
        return 30 if self.module_count == 1 else 50

    def admits_requested_electrical_envelope(
        self, *, current_a: float, voltage_v: float,
    ) -> bool:
        return (
            type(current_a) in (float, int)
            and type(voltage_v) in (float, int)
            and isfinite(current_a) and isfinite(voltage_v)
            and 0.02 <= current_a <= self.maximum_current_a
            and 1 <= voltage_v <= 200
            and current_a * voltage_v <= self.maximum_power_w
        )
