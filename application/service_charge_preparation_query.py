"""Read-only current-battery model-charge readiness from canonical files.

No live Output inference, no hardware operations, no new journal. A read of
DONE describes *historical* OFF only; D18 independent charge/REST acceptance
remains a separate owner.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pb_domain import BatteryIdentity
from runtime.charge.start_pending import SESSION_FILE
from application.service_charge_preparation_status import (
    ChargePreparationStatus, assess_charge_preparation,
)


async def query_selected_charge_preparation(
    battery: BatteryIdentity, *, session_file: str | Path = SESSION_FILE,
    registry: Any = None,
) -> ChargePreparationStatus:
    if not isinstance(battery, BatteryIdentity):
        raise ValueError("registered_battery_required")
    file = Path(session_file)
    document = None
    if not file.is_symlink():
        try:
            if file.is_file() and 0 < file.stat().st_size <= 1024 * 1024:
                data = json.loads(file.read_text(encoding="utf-8"))
                document = data if isinstance(data, dict) else None
        except (OSError, ValueError, UnicodeError):
            document = None
    # For absent or foreign session, do not request the model review; a
    # prior unrelated battery record cannot influence the selected card.
    if not isinstance(document, dict) or document.get("v2_battery_id") != battery.battery_id:
        return assess_charge_preparation(battery, document, None)
    if registry is None:
        import battery_registry as registry
    current = await registry.latest_service_review(battery.battery_id)
    return assess_charge_preparation(battery, document, current)


__all__ = ["query_selected_charge_preparation"]
