"""D34.30 original D18 LOAD_TEST -> application-specific function evidence.

One reviewed finite CC load with a qualified four-wire endpoint can answer
ONE narrow tested-use-case question. It is not CCA, Ri, SOC, C20 or chemical
restoration. No BW driver, clock, actuator, database or extra review writer.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class LoadFunctionEvidence:
    outcome: str
    reason: str
    measurement_reference: str = ""
    observed_terminal_voltage_v: float | None = None
    reviewed_minimum_voltage_v: float | None = None
    conservative_voltage_uncertainty_v: float | None = None
    tested_use_reference: str = ""
    physical_load_off_reference: str = ""

    def to_document(self):
        return {
            **vars(self),
            "charge_need_established": False,
            "state_of_charge_established": False,
            "nominal_capacity_established": False,
            "chemical_restoration_proven": False,
            "actuator_grant": False,
        }


def review_original_d18_load_function(
        program, history, *, session_id, config):
    """Assess *completed* original D18 LOAD_TEST and exact reviewed criterion.

    A test that was incomplete, unsafe, not under qualified Kelvin load, or
    does not separate threshold from measurement uncertainty is UNKNOWN.
    No uncontrolled next discharge or additional electric work is requested.
    """
    default=LoadFunctionEvidence("COMPLETED","original_load_test_not_qualified")
    if (not isinstance(program,Mapping)
            or not isinstance(history,(tuple,list))
            or not isinstance(config,Mapping)
            or not isinstance(session_id,str) or not session_id):
        return default
    binding=config.get("load_test")
    if not isinstance(binding,Mapping):
        return default
    stages={s["id"]:s for s in program.get("stages",())
            if isinstance(s,Mapping) and "id" in s}
    source=stages.get(binding.get("stage_id"))
    if (not isinstance(source,Mapping) or source.get("operation")!="bw_discharge"
            or source.get("method_profile",{}).get("kind")!="d18"):
        return default
    reviewed=source["method_profile"]["document"]
    if (reviewed.get("mode")!="LOAD_TEST"
            or reviewed.get("regulation")!="CC"
            or reviewed.get("battery_id")!=program.get("battery_id")
            or reviewed.get("method_reference")!=source.get("method_reference")
            or type(reviewed.get("target_active_s")) not in (int,float)
            or not isfinite(reviewed["target_active_s"])
            or reviewed["target_active_s"]<=0):
        return default
    event=next((e for e in reversed(history)
                if isinstance(e,Mapping)
                and e.get("stage")==binding["stage_id"]),None)
    if event is None or event.get("visit")!=1 or event.get("outcome")!="COMPLETED":
        return default
    observed=event.get("observed")
    if not isinstance(observed,Mapping):
        return default
    terminal=observed.get("discharge")
    reading=observed.get("bw_terminal_measurement")
    if not isinstance(terminal,Mapping) or not isinstance(reading,Mapping):
        return default
    vals=reading.get("values")
    if not isinstance(vals,Mapping):
        return default
    actual_v=vals.get("voltage_v")
    actual_i=vals.get("current_a")
    minimum=binding.get("minimum_terminal_voltage_v")
    error=binding.get("voltage_uncertainty_v")
    if any(type(x) not in (float,int) or not isfinite(x)
           for x in (actual_v,actual_i,minimum,error)):
        return default
    if actual_v<=0 or actual_i<=0 or minimum<=0 or error<0:
        return default
    on_seconds=terminal.get("possibly_on_s")
    charge_session=f"{session_id}:{source['id']}:1"
    if (terminal.get("session_id")!=charge_session
            or event.get("discharge_session")!=charge_session
            or terminal.get("finalized_result")!="PARTIAL"
            or terminal.get("reason")!="PROFILE_COMPLETE"
            or terminal.get("off_proven") is not True
            or terminal.get("qualified_coverage") is not True
            or type(on_seconds) not in (int,float)
            or not isfinite(on_seconds)
            or on_seconds<reviewed["target_active_s"]
            or type(reviewed.get("cc_current_tolerance_a")) not in (int,float)
            or abs(actual_i-reviewed["target_setpoint"])
               >reviewed["cc_current_tolerance_a"]
            or reading.get("source")!="bw600"
            or reading.get("quality")!="qualified"
            or reading.get("session")!=session_id
            or reading.get("stage")!=source["id"]
            or reading.get("visit")!=1
            or not isinstance(reading.get("source_epoch"),str)
            or not reading["source_epoch"]
            or type(reading.get("source_sequence")) is not int
            or not isinstance(reading.get("source_reference"),str)
            or not reading["source_reference"]):
        return default
    for field in ("rd_off_reference","bw_off_reference",
                  "physical_load_off_reference","through_off_exposure_reference"):
        value=terminal.get(field)
        if not isinstance(value,str) or not value.strip():
            return default
    # Extra conservatism: analysis is not the load owner and the published
    # method must have completed through physical OFF before this decision.
    lower=actual_v-error
    upper=actual_v+error
    verdict=("GOAL_REACHED" if lower>=minimum else
             "NO_EFFECT" if upper<minimum else "COMPLETED")
    reason={
        "GOAL_REACHED":"reviewed_load_use_case_supported",
        "NO_EFFECT":"reviewed_load_use_case_insufficient",
        "COMPLETED":"load_voltage_near_criterion_uncertain",
    }[verdict]
    return LoadFunctionEvidence(
        verdict,reason,
        measurement_reference=(reading["source_reference"]+":"+
                               str(reading["source_sequence"])),
        observed_terminal_voltage_v=float(actual_v),
        reviewed_minimum_voltage_v=float(minimum),
        conservative_voltage_uncertainty_v=float(error),
        tested_use_reference=binding["criterion_reference"],
        physical_load_off_reference=terminal["physical_load_off_reference"],
    )


__all__=["LoadFunctionEvidence","review_original_d18_load_function"]
