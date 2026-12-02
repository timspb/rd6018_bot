"""Optional BW600 observation projection using the RD owner's existing decoder.

This is a consumer of ProtocolCandidate, not another transport/codec/driver.
Until the actual FX source and metrology are accepted, all values remain raw
candidate wire readings. No conversion to qualified current or physical OFF.
Importing this module does not require the RD checkout or a connected device.
"""
from math import isfinite

def _numeric(value):
    return float(value) if type(value) in (int,float) and isfinite(value) else None

def project_candidate(candidate, *, received_at_s, epoch, sequence):
    """Project a single externally decoded frame; no cache merge, no polling."""
    if (type(received_at_s) not in (int,float) or not isfinite(received_at_s)
            or not isinstance(epoch,str) or not epoch.strip()
            or type(sequence) is not int or sequence<0):
        raise ValueError("valid host receipt identity required")
    # Lazy import from the one existing BW600 protocol owner.
    from runtime.discharge.bw600_candidate_reader import ProtocolCandidate, CandidateTransport
    from runtime.discharge.bw600_candidate_codec import magnitude_from_wifi
    if not isinstance(candidate,ProtocolCandidate):
        raise ValueError("canonical BW candidate required")
    o=candidate.observation
    s=candidate.settings
    magnitude=(magnitude_from_wifi(o) if candidate.transport is CandidateTransport.WIFI
               else abs(o.signed_current_a) if o.signed_current_a is not None else None)
    return {
        "source":"bw600.candidate",
        "device_reference":candidate.device_reference,
        "transport":candidate.transport.value,
        "epoch":epoch,"sequence":sequence,
        "received_at_s":float(received_at_s),
        "sample_at_s":None,
        "quality":"UNQUALIFIED_FX_CANDIDATE",
        "raw_voltage_v":_numeric(o.voltage_v),
        "raw_signed_current_a":_numeric(o.signed_current_a),
        "raw_current_magnitude_a":_numeric(magnitude),
        "raw_direction_known_by_wire":o.direction_known is True,
        "raw_power_w":_numeric(o.power_w),
        "raw_energy_counter_wh":_numeric(o.energy_wh),
        "raw_charge_counter_ah":_numeric(o.charge_ah),
        "raw_cpu_c":_numeric(o.cpu_c),
        "raw_probe_c":_numeric(o.probe_c),
        "raw_mos_c":_numeric(o.mos_c),
        "raw_software_run":o.running if type(o.running) is bool else None,
        "raw_settings":None if s is None else {
            "mode":s.mode.value if s.mode is not None else None,
            "target":_numeric(s.target),"cutoff_v":_numeric(s.cutoff_v),
            "time_s":_numeric(s.time_s),"ocp_a":_numeric(s.ocp_a),"opp_w":_numeric(s.opp_w),
            "probe_limit_c":_numeric(s.probe_limit_c),"mos_limit_c":_numeric(s.mos_limit_c),
        },
        "battery_voltage_v":None,"battery_signed_current_a":None,
        "physical_load_state":None,"xh_charge_path_state":None,
        "direction_qualified":False,"adc_freshness_qualified":False,
    }
