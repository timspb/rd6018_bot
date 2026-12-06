"""D34.45: original model NORMAL -> independently reviewed D18 LOAD_TEST.

Pure composition, not a load controller. Exact reviewed D18/REST/tested-use
method supplies all numeric limits. No CCA, C20 or unknown-SOC claim.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict,dataclass
from hashlib import sha256
from math import isfinite
import json

from runtime.discharge.postcharge_rest import PostChargeRestMethod
from runtime.discharge.program import ReviewedProgram,DischargeProgram,DischargeRegulation
from runtime.charge.programs.research_program_schema import validate_research_program


@dataclass(frozen=True)
class ReviewedLoadTestMethod:
    discharge: ReviewedProgram
    rest: PostChargeRestMethod
    maximum_rest_s: float
    tested_use_reference: str
    minimum_terminal_voltage_v: float
    voltage_uncertainty_v: float
    independent_review_reference: str

    def __post_init__(self):
        if (not isinstance(self.discharge,ReviewedProgram)
                or self.discharge.mode is not DischargeProgram.LOAD_TEST
                or self.discharge.regulation is not DischargeRegulation.CC
                or self.discharge.target_active_s is None
                or self.discharge.cc_current_tolerance_a is None
                or not isinstance(self.rest,PostChargeRestMethod)
                or any(type(v) not in (int,float) or not isfinite(v)
                       for v in (self.maximum_rest_s,self.minimum_terminal_voltage_v,
                                 self.voltage_uncertainty_v))
                or self.maximum_rest_s<=self.rest.minimum_rest_s
                or self.minimum_terminal_voltage_v<=0
                or self.voltage_uncertainty_v<=0
                or self.voltage_uncertainty_v>=self.minimum_terminal_voltage_v
                or not all(isinstance(v,str) and v.strip()==v and v
                           for v in (self.tested_use_reference,
                                     self.independent_review_reference))
                or self.tested_use_reference==self.independent_review_reference):
            raise ValueError("load test requires independent exact D18/REST/use-case review")

    def snapshot(self):
        return {
            "discharge":{**asdict(self.discharge),
                         "mode":self.discharge.mode.value,
                         "regulation":self.discharge.regulation.value},
            "rest":asdict(self.rest),
            "maximum_rest_s":float(self.maximum_rest_s),
            "tested_use_reference":self.tested_use_reference,
            "minimum_terminal_voltage_v":float(self.minimum_terminal_voltage_v),
            "voltage_uncertainty_v":float(self.voltage_uncertainty_v),
            "independent_review_reference":self.independent_review_reference,
        }


def load_test_program_id(battery_id,model_program,method: ReviewedLoadTestMethod):
    if (model_program["battery_id"]!=battery_id
            or not isinstance(method,ReviewedLoadTestMethod)
            or method.discharge.battery_id!=battery_id):
        raise ValueError("exact-battery source required")
    payload=json.dumps({
        "battery":battery_id,
        "model_id":model_program["id"],
        "model_version":model_program["version"],
        "method":method.snapshot(),
    },sort_keys=True,allow_nan=False,separators=(",",":"))
    return "S02_reviewed_load_"+sha256(payload.encode()).hexdigest()[:20]


def source_backed_load_test(*,model_program,method:ReviewedLoadTestMethod,
                            version:int):
    if (model_program["purpose"]!="routine"
            or type(version) is not int or version<1
            or model_program["stages"][0]["operation"]!="diagnostics"
            or model_program["stages"][-1]["operation"]!="disposition"):
        raise ValueError("source S01 model NORMAL required")
    battery_id=model_program["battery_id"]
    ident=load_test_program_id(battery_id,model_program,method)
    stages=deepcopy(model_program["stages"][:-1])
    if (not any(s["id"]=="native_main"
                and s["operation"]=="native" for s in stages)
            or any(s["operation"] not in ("diagnostics","native","finish")
                   for s in stages)):
        raise ValueError("original model NORMAL and optional maker FINISH required")
    last=stages[-1]
    last["transitions"]=[{"to":"preload_rest"}]
    profile=method.discharge
    stages.extend([
        {"id":"preload_rest","operation":"rest",
         "method_reference":method.rest.method_reference,
         "method_profile":{"kind":"rest","document":asdict(method.rest)},
         "working_s":float(method.rest.minimum_rest_s),
         "limits":{"max_s":float(method.maximum_rest_s)}},
        {"id":"reviewed_load","operation":"bw_discharge",
         "method_reference":profile.method_reference,
         "method_profile":{"kind":"d18","document":method.snapshot()["discharge"]},
         "limits":{"max_s":float(profile.limits.wall_s),
                   "max_sample_gap_s":float(profile.max_sample_gap_s)}},
        {"id":"load_function","operation":"analysis",
         "working_s":1.,"limits":{"max_s":60.},
         "method_profile":{"kind":"function","document":{
             "charge_stage_id":"native_main",
             "review_scope":"function:after_model_normal",
             "load_test":{
                 "stage_id":"reviewed_load",
                 "criterion_reference":method.tested_use_reference,
                 "minimum_terminal_voltage_v":float(method.minimum_terminal_voltage_v),
                 "voltage_uncertainty_v":float(method.voltage_uncertainty_v)}}}},
        {"id":"disposition","operation":"disposition",
         "limits":{"max_s":60.}},
    ])
    return validate_research_program({
        "id":ident,"version":version,"battery_id":battery_id,
        "purpose":"diagnostic",
        "limits":{"max_total_s":model_program["limits"]["max_total_s"]+
                  float(method.maximum_rest_s)+float(profile.limits.wall_s)+180.,
                  "max_transitions":len(stages)+4},
        "stages":stages,
    })


__all__=["ReviewedLoadTestMethod","load_test_program_id","source_backed_load_test"]
