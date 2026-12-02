"""D34 results projection from ORIGINAL D18 SequenceDecision and local inputs.

No second telemetry source, history store, output writer or self-derived
chemical/physical completion claim. The caller is the existing active owner.
"""
from __future__ import annotations

from math import isfinite
from typing import Any, Mapping

from runtime.discharge.sequence import SequenceDecision
from application.operator_recovery_clearance import VerifiedOffEvidence

_FIELDS = frozenset({
    "voltage_v","battery_voltage_v","output_voltage_v",
    "current_a","temperature_c","output_power_w",
    "set_voltage_v","set_current_a","is_cv","is_cc","regulation_code",
    "output_on","protection_code","rd_counter_ah","rd_counter_wh",
    "charge_ah","charge_wh","discharge_ah","discharge_wh",
    "sg_cell_1","sg_cell_2","sg_cell_3","sg_cell_4","sg_cell_5","sg_cell_6",
})
_SOURCES = frozenset({"native_rd","bw600","operator"})


def project_research_result(decision:SequenceDecision, *,
                            existing_session_id:str, qualified_samples,
                            now_monotonic:float, max_age_s:float,
                            source_history_refs:tuple[str,...]=(),
                            physical_off_witness:VerifiedOffEvidence|None=None,
                            rd_exposure_samples=None,discharge_ticks=None,
                            max_exposure_gap_s:float|None=None)->dict:
    """Return observable state and actual per-source values, without inferring SOC."""
    if (not isinstance(decision,SequenceDecision)
            or decision.cursor.plan.research_document_json is None):
        raise ValueError("reviewed D18 research cursor required")
    if (type(existing_session_id) is not str or not existing_session_id.strip()
            or len(existing_session_id)>120):
        raise ValueError("existing original session id required")
    if (type(now_monotonic) not in (int,float) or not isfinite(now_monotonic)
            or type(max_age_s) not in (int,float) or not isfinite(max_age_s)
            or max_age_s<=0
            or not isinstance(qualified_samples,(tuple,list))
            or type(source_history_refs) is not tuple
            or any(type(x) is not str or not x.strip()
                   for x in source_history_refs)):
        raise ValueError("bounded observation context required")
    latest={}
    for sample in qualified_samples:
        if (not isinstance(sample,Mapping)
                or sample.get("source") not in _SOURCES
                or sample.get("quality")!="qualified"
                or type(sample.get("timestamp_s")) not in (int,float)
                or not isfinite(sample["timestamp_s"])
                or not now_monotonic-max_age_s<=sample["timestamp_s"]<=now_monotonic
                or not isinstance(sample.get("values"),Mapping)):
            continue
        values={
            key:float(value) for key,value in sample["values"].items()
            if key in _FIELDS and type(value) in (int,float) and isfinite(value)
        }
        if not values:
            continue
        source=sample["source"]
        if (source in latest and sample["timestamp_s"]<=latest[source]["timestamp_s"]):
            continue
        latest[source]={
            "timestamp_s":float(sample["timestamp_s"]),
            "values":values,
            "source_reference":sample.get("source_reference"),
            "source_epoch":sample.get("source_epoch"),
            "observation_quality":"qualified_by_existing_source",
        }
    dose=None
    if rd_exposure_samples is not None or discharge_ticks is not None:
        if max_exposure_gap_s is None:
            raise ValueError("reviewed original exposure sample gap required")
        from runtime.charge.analytics.research_exposure_summary import (
            summarize_program_observed_exposure,
        )
        dose=summarize_program_observed_exposure(
            rd_exposure_samples=rd_exposure_samples or (),
            discharge_ticks=discharge_ticks or {},
            session_id=existing_session_id,max_gap_s=max_exposure_gap_s)
    context=decision.metadata()
    context.update({
        "session_id":existing_session_id,
        "actual_measurements_by_source":latest,
        "observed_stage_and_program_exposure":dose,
        "source_history_references":list(source_history_refs),
        "physical_output_off_confirmed_by_owner":(
            isinstance(physical_off_witness,VerifiedOffEvidence)),
        "chemical_goal_qualified":False,
        "battery_operational_fitness_qualified":False,
        "bw600_physical_acceptance_proven":False,
    })
    return context


__all__=["project_research_result"]
