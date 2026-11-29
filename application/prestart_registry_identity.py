"""Resolve registered battery identity for START without selecting a program.

The real battery catalog is authoritative for model/manufacturer when a
request identifies a stored battery. Unknown or unavailable registry leaves
the existing generic START path unchanged. A conflicting known record is
not silently replaced by an anonymous battery identity.
"""
from __future__ import annotations

import logging
from typing import Any

from pb_domain import BatteryIdentity, BatteryChemistry

logger = logging.getLogger(__name__)


async def resolve_registered_prestart_identity(*, battery_id: str,
                                               chemistry: BatteryChemistry,
                                               capacity_ah: float,
                                               registry: Any = None) -> BatteryIdentity | None:
    if registry is None:
        import battery_registry as registry
    try:
        record = await registry.get_battery(battery_id)
    except Exception:
        logger.debug("Pre-START registered battery identity unavailable", exc_info=True)
        return None
    if record is None:
        return None
    identity = record.identity
    if identity.chemistry is not chemistry or abs(identity.nominal_capacity_ah-float(capacity_ah)) > 1e-9:
        raise ValueError("stored battery identity conflicts with selected profile/capacity")
    return identity
