"""Pure JSON/CSV evidence exporter for shared journal adapters.

No database, file write, scheduler, actuator or UI is owned here.
"""
from __future__ import annotations

import csv
import io
import json
from math import isfinite

from runtime.discharge.cc_measurements import CCSample, valid_sample
from runtime.discharge.cc_session import CCSession


_FIELDS = ("monotonic_s", "voltage_v", "current_a", "epoch",
           "fresh", "load_confirmed", "source_timestamp_utc",
           "battery_temperature_c", "load_temperature_c", "valid")


def _safe_num(value):
    if type(value) in (float, int) and not isfinite(value):
        return None
    return value


def measurement_rows(session: CCSession) -> list[dict]:
    rows = []
    for sample in session.measurements.raw_samples:
        if not isinstance(sample, CCSample):
            continue
        rows.append({
            "monotonic_s": _safe_num(sample.monotonic_s),
            "voltage_v": _safe_num(sample.voltage_v),
            "current_a": _safe_num(sample.current_a),
            "epoch": sample.epoch,
            "fresh": sample.fresh,
            "load_confirmed": sample.load_confirmed,
            "source_timestamp_utc": sample.source_timestamp_utc,
            "battery_temperature_c": _safe_num(sample.battery_temperature_c),
            "load_temperature_c": _safe_num(sample.load_temperature_c),
            "valid": valid_sample(sample),
        })
    return rows


def export_json(session: CCSession) -> str:
    return json.dumps(
        {"schema": "bw600_cc_offline_v1",
         "result": session.report(),
         "samples": measurement_rows(session)},
        allow_nan=False, ensure_ascii=False, sort_keys=True,
    )


def export_csv(session: CCSession) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=_FIELDS)
    writer.writeheader()
    writer.writerows(measurement_rows(session))
    return output.getvalue()
