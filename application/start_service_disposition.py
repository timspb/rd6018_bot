"""Current registry-based service recheck inside existing serialized START.

This is not a second START gate, timer or executor: it reuses the very same
D18 preflight assessment and the current Native/Safety snapshot *after*
the external operator preview, before any start-pending or physical writes.

A current independent dangerous-defect review or ADEQUATE+NO_CHARGE review
must survive the interval between preflight and physical START. Unknown
function/charge need does not require C20 or BW600 for ordinary charging.
"""
from __future__ import annotations

from typing import Any

from pb_domain import BatteryIdentity
from application.recipe_policy import chemistry_for_profile
from application.prestart_registry_identity import resolve_registered_prestart_identity
from application.prestart_service_read_model import load_initial_service_assessment
from application.prestart_service_disposition import no_start_service_reason
from runtime.charge.evidence.service_assessment import ServiceObservation


async def recheck_current_service_before_start(
    *, profile: str, battery_id: str, capacity_ah: float,
    snapshot: Any, registry: Any = None,
) -> str | None:
    """Use existing registered identity and D18 advice, no hardware command.

    A known incompatible *registered* battery is not replaced with an
    anonymous identity. Independent safety remains the existing port.
    """
    chemistry = chemistry_for_profile(profile)
    identity = await resolve_registered_prestart_identity(
        battery_id=battery_id, chemistry=chemistry,
        capacity_ah=capacity_ah, registry=registry,
    )
    if identity is None:
        identity = BatteryIdentity(
            battery_id=battery_id, chemistry=chemistry,
            nominal_capacity_ah=float(capacity_ah),
        )
    assessment = await load_initial_service_assessment(
        battery=identity,
        observation=ServiceObservation(
            snapshot.battery_voltage_v, snapshot.current_a,
            snapshot.temp_ext_c,
            "start_owner_canonical_live_snapshot",
            f"start-owner:{battery_id}", True,
        ),
        registry=registry,
    )
    return no_start_service_reason(assessment)
