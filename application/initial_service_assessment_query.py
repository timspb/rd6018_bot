"""Read-only operator query for initial battery assessment before charge selection.

Uses the existing battery registry and canonical ExecutionPort read_live.
An absent device or stale sensor cannot provide a fresh assessment; no
hardware operations, extra sampling task or diagnostic timer are created.
"""
from __future__ import annotations

from typing import Any

from application.execution_port import get_or_create_execution_port
from application.prestart_service_read_model import load_initial_service_assessment
from runtime.safety.output_policy import snapshot_from_live
from runtime.charge.evidence.service_assessment import ServiceAssessment, ServiceObservation


async def query_initial_service_for_operator(*, app: Any, battery_id: str,
                                             registry: Any = None,
                                             port: Any = None) -> ServiceAssessment:
    if registry is None:
        import battery_registry as registry
    record = await registry.get_battery(battery_id)
    if record is None:
        raise KeyError(f"battery not registered: {battery_id}")
    try:
        live = await (port or get_or_create_execution_port(app)).read_live()
        snapshot = snapshot_from_live(live)
    except Exception:
        snapshot = None
    if snapshot is None:
        observation = ServiceObservation(None, None, None,
             "canonical_live_snapshot_unavailable", f"battery:{battery_id}", False)
    else:
        observation = ServiceObservation(
            snapshot.battery_voltage_v, snapshot.current_a, snapshot.temp_ext_c,
            "canonical_live_snapshot", f"battery:{battery_id}", True)
    return await load_initial_service_assessment(
        battery=record.identity, observation=observation, registry=registry)
