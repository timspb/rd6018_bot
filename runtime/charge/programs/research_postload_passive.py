"""D34 positive passive D18 visit between a completed load and recharge.

This is NOT a second R18 observer or charge permission. The original D18
tick already required fresh RD OFF for every passive visit and the existing
Native qualifier produced the scoped report. This read-only guard checks the
immutable D18 journal before re-entering the original model-current guard.
"""
from __future__ import annotations

from collections.abc import Mapping


def _native_off(source,*,stage,visit,session_id):
    if not isinstance(source,Mapping):
        return False
    values=source.get("values")
    return (source.get("source")=="native_rd"
            and source.get("quality")=="qualified"
            and source.get("stage")==stage["id"]
            and source.get("visit")==visit
            and isinstance(source.get("session"),str)
            and bool(source["session"])
            and (session_id is None or source["session"]==session_id)
            and isinstance(source.get("source_reference"),str)
            and source["source_reference"].startswith("esp_native_generation:")
            and isinstance(values,Mapping)
            and type(values.get("output_on")) in (int,float)
            and values["output_on"]==0
            and type(values.get("current_a")) in (int,float)
            and values["current_a"]>=0)


def original_postload_passive_visit(event,*,stage,visit,session_id=None,
                                    battery_id=None):
    """Exact completed D18 passive visit and original Native R18 OFF.

    An operator SG result cannot replace original RD output evidence; both
    are required for an actual manual stage before another model charge.
    """
    if (not isinstance(event,Mapping) or not isinstance(stage,Mapping)
            or stage.get("operation") not in ("rest","analysis","manual")
            or event.get("stage")!=stage.get("id")
            or event.get("visit")!=visit
            or event.get("outcome") not in (
                "COMPLETED","GOAL_REACHED","PLANNED_DOSE")):
        return False
    observed=event.get("observed")
    evidence=observed.get("last_qualified_measurement") if isinstance(
        observed,Mapping) else None
    if stage["operation"]!="manual":
        return _native_off(evidence,stage=stage,visit=visit,
                           session_id=session_id)
    if not isinstance(evidence,Mapping):
        return False
    values=evidence.get("values")
    return (evidence.get("source")=="operator"
            and evidence.get("quality")=="qualified"
            and isinstance(evidence.get("session"),str)
            and bool(evidence["session"])
            and (session_id is None or evidence["session"]==session_id)
            and evidence.get("stage")==stage["id"]
            and evidence.get("visit")==visit
            and evidence.get("battery_id")==battery_id
            and isinstance(evidence.get("source_reference"),str)
            and evidence["source_reference"].startswith(
                f"manual_sg:{battery_id}:")
            and isinstance(values,Mapping)
            and type(values.get(stage["observation_field"])) in (int,float)
            and values[stage["observation_field"]]>0
            and _native_off(observed.get("native_off_confirmation"),
                            stage=stage,visit=visit,session_id=session_id))


__all__=["original_postload_passive_visit"]
