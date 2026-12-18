"""Discharge chart adapter: delegates rendering to existing RD graphing.py.

Only a contiguous sequence with independently timestamped valid observations
is rendered. No synthetic x-axis, gap bridging, or new matplotlib renderer.
"""
from __future__ import annotations

from io import BytesIO

from runtime.discharge.cc_measurements import CCMeasurements, valid_sample


def render_discharge_ui_chart(measurements: CCMeasurements) -> BytesIO | None:
    if measurements.gaps or len(measurements.samples) < 2:
        # The existing graphing renderer connects adjacent points; fail closed
        # rather than visually conceal missing observations.
        return None
    samples = measurements.samples
    if not all(valid_sample(s) and s.source_timestamp_utc for s in samples):
        return None
    from graphing import generate_chart
    has_battery_t = all(s.battery_temperature_c is not None
                        for s in samples)
    return generate_chart(
        [s.source_timestamp_utc for s in samples],
        [s.voltage_v for s in samples],
        [s.current_a for s in samples],
        ([s.battery_temperature_c for s in samples]
         if has_battery_t else None),
    )
