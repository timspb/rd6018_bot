"""D34 read model for dose from the EXISTING RD and D18 integrators.

Reuses recovery_exposure_sample/summarize_recovery_exposure and the D18
DischargeTick reducer. This is not a second telemetry accumulator, persisted
history, physical limit or permission to expose the battery to more current.
Intervals with unqualified gaps are NOT substituted with zero exposure.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Mapping

from runtime.telemetry.accumulator import summarize_recovery_exposure
from runtime.discharge.offline_monitor import DischargeTick
from runtime.discharge.samples import sample_proven


def summarize_program_observed_exposure(
    *, rd_exposure_samples, discharge_ticks: Mapping[tuple, DischargeTick],
    session_id: str, max_gap_s: float,
) -> dict[str, Any]:
    """Project per-stage visitation + whole-program *observed* Ah/Wh only.

    Native samples are the accepted originals; each `segment` is exactly
    [session_id, stage_id, visit]. The existing summarizer itself excludes
    unqualified, replayed, inter-epoch, OFF and gapped intervals. D18 returns
    a cumulative dose per load attempt, never sum successive ticks of one
    attempt. These totals do not qualify CAPACITY or hard protection limits.
    """
    if not isinstance(session_id,str) or not session_id:
        raise ValueError("original research session ID required")
    if type(rd_exposure_samples) not in (tuple,list) or not isinstance(discharge_ticks,Mapping):
        raise ValueError("owner evidence collections required")
    segments:dict[tuple,list] = defaultdict(list)
    for sample in rd_exposure_samples:
        if not isinstance(sample,Mapping):
            continue
        segment=sample.get("segment")
        if (type(segment) is list and len(segment)==3
                and segment[0]==session_id and type(segment[1]) is str
                and type(segment[2]) is int and segment[2]>0):
            segments[(segment[1],segment[2])].append(sample)
    stages={}
    charge_ah=charge_wh=discharge_ah=discharge_wh=0.
    coverage_rejected=0
    for (stage,visit),original in sorted(segments.items()):
        report=summarize_recovery_exposure(original,max_gap_s=max_gap_s)
        result={"stage":stage,"visit":visit,"direction":"charge",
                "observed_charge_ah":report["estimated_ah"],
                "observed_charge_wh":report["estimated_wh"],
                "observed_on_interval_s":report["observed_on_interval_s"],
                "qualified_intervals":report["accepted_intervals"],
                "rejected_intervals":report["rejected_intervals"],
                "coverage":report["coverage"],
                "physical_exposure_limit_proven":False}
        stages[(stage,visit)]=result
        charge_ah+=report["estimated_ah"]
        charge_wh+=report["estimated_wh"]
        coverage_rejected+=report["rejected_intervals"]
    seen_discharges=set()
    for key,tick in sorted(discharge_ticks.items()):
        if (not isinstance(key,tuple) or len(key)!=2
                or type(key[0]) is not str or type(key[1]) is not int
                or key[1]<1 or not isinstance(tick,DischargeTick)):
            raise ValueError("exact D18 discharge visitation required")
        if tick.attempt.session_id in seen_discharges:
            raise ValueError("D18 discharge attempt reused across visits")
        seen_discharges.add(tick.attempt.session_id)
        if tick.attempt.qualified_coverage is not True:
            raise ValueError("unqualified D18 dose cannot count")
        last=tick.attempt.last_sample
        if last is None or sample_proven(last) is not True:
            raise ValueError("actual qualified D18 endpoint required")
        result={"stage":key[0],"visit":key[1],"direction":"discharge",
                "observed_discharge_ah":tick.attempt.observed_ah,
                "observed_discharge_wh":tick.attempt.observed_wh,
                "discharge_session":tick.attempt.session_id,
                "qualified_samples":tick.attempt.sample_count,
                "physical_load_off_proven":False,
                "capacity_qualified":False}
        if key in stages:
            raise ValueError("concurrent charge and discharge under same stage visit")
        stages[key]=result
        discharge_ah+=tick.attempt.observed_ah
        discharge_wh+=tick.attempt.observed_wh
    return {
        "session":session_id,
        "stages":[stages[k] for k in sorted(stages)],
        "program_observed_charge_ah":charge_ah,
        "program_observed_charge_wh":charge_wh,
        "program_observed_discharge_ah":discharge_ah,
        "program_observed_discharge_wh":discharge_wh,
        "native_rejected_intervals":coverage_rejected,
        "source":"existing_rd_exposure_and_D18_integrators",
        "observed_intervals_only":True,
        "electrical_dose_limit_proven":False,
        "complete_exposure_coverage_proven":False,
        "capacity_from_unknown_soc":False,
    }


__all__=["summarize_program_observed_exposure"]
