"""Streaming original D08 Native interval reducer shared by D34.

Same validation/credit semantics as the previous summarize_recovery_exposure,
without storing every Native callback or rebuilding all prior intervals on
each research tick. The original source schema and stage identities remain.
Never turn an observed interval into proof of continuous physical ON.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from collections.abc import Mapping
from rd6018_telemetry import finite_float
from runtime.telemetry.accumulator import EXPOSURE_SCHEMA_VERSION,_EXPOSURE_SOURCES


@dataclass
class _Cadence:
    count:int=0
    minimum:float|None=None
    maximum:float|None=None
    total:float=0.

    def add(self,value):
        self.count+=1
        self.minimum=value if self.minimum is None else min(value,self.minimum)
        self.maximum=value if self.maximum is None else max(value,self.maximum)
        self.total+=value

    def snapshot(self):
        return {"count":self.count,"min_s":self.minimum,"max_s":self.maximum,
                "mean_s":self.total/self.count if self.count else None}


class RecoveryExposureStream:
    """One bounded-state reducer per original session/Native stage visit."""

    def __init__(self,*,max_gap_s):
        if type(max_gap_s) not in (int,float) or not isfinite(max_gap_s) or max_gap_s<=0:
            raise ValueError("positive observation gap required")
        self.max_gap_s=float(max_gap_s)
        self.active_s=0.
        self.ah=0.
        self.wh=0.
        self.accepted=0
        self.rejected=0
        self.off_intervals=0
        self.legacy_samples=0
        self._previous=None
        self._high_water={}
        self._consumed_cadence=_Cadence()
        self._callback_cadence=_Cadence()

    def observe(self,sample):
        active_s,ah,wh=self.active_s,self.ah,self.wh
        accepted,rejected=self.accepted,self.rejected
        off_intervals,legacy_samples=self.off_intervals,self.legacy_samples
        previous=self._previous
        high_water=self._high_water
        max_gap_s=self.max_gap_s
        for sample in (sample,):
            before, previous = previous, None
            if not isinstance(sample, Mapping):
                if before is not None:
                    rejected += 1
                continue
            if sample.get("schema_version") != EXPOSURE_SCHEMA_VERSION:
                legacy_samples += 1
                rejected += 1
                continue
            fields = sample.get("fields")
            epoch = sample.get("process_epoch")
            consumed = finite_float(sample.get("consumed_monotonic"))
            if (sample.get("valid") is not True or not isinstance(fields, Mapping)
                    or set(fields) != set(_EXPOSURE_SOURCES)
                    or not isinstance(epoch,str) or not epoch or consumed is None
                    or type(sample.get("consumed_monotonic")) not in (float,int)
                    or not isinstance(sample.get("segment"),list)):
                rejected += 1
                continue
            # Stored evidence is untrusted input: validate the numeric fields
            # needed by the integration; malformed rows are gaps, not exceptions.
            if any(not isinstance(f,Mapping) or finite_float(f.get("stamp")) is None
                   or finite_float(f.get("value")) is None
                   or type(f.get("generation")) is not int
                   or type(f.get("device_id")) is not int or type(f.get("key")) is not int
                   for f in fields.values()):
                rejected += 1
                continue
            if (len({f["generation"] for f in fields.values()}) != 1
                    or any(type(f["value"]) not in (float,int) or type(f["stamp"]) not in (float,int)
                           for f in fields.values())
                    or any(fields[k]["value"] < 0 for k in ("current","power","voltage","battery_voltage"))
                    or fields["output_state_code_v2"]["value"] not in (0.,1.)
                    or fields["regulation_code"]["value"] not in (0.,1.)
                    or any(fields[k]["value"] <= 0 for k in ("set_voltage_readback_v2","set_current_readback_v2"))
                    or len({(f["device_id"],f["key"]) for f in fields.values()}) != len(fields)
                    or any(f.get("source") != "esp_native_api" or f.get("source_key") != _EXPOSURE_SOURCES[k]
                           or f.get("native_type") != "SensorState" or f.get("status") != "ok"
                           for k,f in fields.items())):
                rejected += 1
                continue
            gen = fields["current"]["generation"]
            clock = (epoch,gen)
            marks = high_water.get(clock)
            if marks is not None and (consumed <= marks[0] or any(
                    fields[k]["stamp"] <= marks[1][k] for k in fields)):
                rejected += 1
                continue
            high_water[clock] = (consumed,{k:f["stamp"] for k,f in fields.items()})
            if sample.get("interrupted") is not False:
                rejected += 1
                continue
            previous = sample
            if not before:
                continue
            a,b=before["fields"],fields
            if (before["process_epoch"] != epoch or before["segment"] != sample["segment"]
                    or any(a[k]["generation"] != b[k]["generation"]
                           or (a[k]["device_id"],a[k]["key"]) != (b[k]["device_id"],b[k]["key"])
                           for k in a)):
                rejected += 1
                continue
            deltas=[b[k]["stamp"]-a[k]["stamp"] for k in a]
            consumed_dt=consumed-before["consumed_monotonic"]
            if (any(not 0 < dt <= max_gap_s for dt in deltas)
                    or not 0 < consumed_dt <= max_gap_s):
                rejected += 1
                continue
            self._callback_cadence.add(b["current"]["stamp"]-a["current"]["stamp"])
            self._consumed_cadence.add(consumed_dt)
            if any(a[k]["value"] != b[k]["value"]
                   for k in ("set_voltage_readback_v2","set_current_readback_v2")):
                rejected += 1
                continue
            if a["output_state_code_v2"]["value"] == b["output_state_code_v2"]["value"] == 0:
                off_intervals += 1
                continue
            if a["output_state_code_v2"]["value"] != 1 or b["output_state_code_v2"]["value"] != 1:
                rejected += 1
                continue
            dt=b["current"]["stamp"]-a["current"]["stamp"]
            dp=b["power"]["stamp"]-a["power"]["stamp"]
            active_s += dt
            ah += (a["current"]["value"]+b["current"]["value"])*dt/7200.
            wh += (a["power"]["value"]+b["power"]["value"])*dp/7200.
            accepted += 1

        self.active_s,self.ah,self.wh=active_s,ah,wh
        self.accepted,self.rejected=accepted,rejected
        self.off_intervals,self.legacy_samples=off_intervals,legacy_samples
        self._previous=previous

    def summary(self):
        return {
            "observed_on_interval_s":self.active_s,
            "estimated_ah":self.ah,
            "estimated_wh":self.wh,
            "accepted_intervals":self.accepted,
            "rejected_intervals":self.rejected,
            "observed_off_intervals":self.off_intervals,
            "legacy_unqualified_samples":self.legacy_samples,
            "consumed_cadence":self._consumed_cadence.snapshot(),
            "consumed_current_callback_cadence":self._callback_cadence.snapshot(),
            "coverage":"observed_intervals_only",
            "budget_eligible":False,
        }


__all__=["RecoveryExposureStream"]
