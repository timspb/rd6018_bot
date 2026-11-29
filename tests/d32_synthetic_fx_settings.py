"""Synthetic BW600 FX mode frames for D32 A6 partial software tests ONLY.

Never represents a captured FX frame, accepted USB/Tuya command, true hardware
readback or proof of an electrical output. This is deliberately a test fixture,
not a production transport driver or another controller/clock.
"""
from __future__ import annotations

import struct
from collections.abc import Mapping

from runtime.discharge.bw600_candidate_reader import (
    BW600CandidateReader, CandidateTransport, ProtocolCandidate,
)
from tests.test_d19_bw600_observer_and_interlock import (
    usb_live, usb_settings, wifi_live, wifi_settings,
)

_ACTION_MODE = {"load_cc": "CC", "load_cp": "CP", "load_cr": "CR"}
_ACTION_TARGET = {"load_cc": "target_a", "load_cp": "target_w", "load_cr": "target_ohm"}
_USB_MODE = {"CC": 0, "CP": 3, "CR": 2}


def simulated_observed_settings(
    reader: BW600CandidateReader,
    action: str | None = None,
    params: Mapping | None = None,
) -> ProtocolCandidate:
    """Construct one fake settings observation, not a device setup operation."""
    if action is None:
        if params is not None:
            raise ValueError("unreviewed synthetic mode params")
        return reader.parse(
            usb_live() if reader.transport is CandidateTransport.USB else wifi_live(),
            usb_settings() if reader.transport is CandidateTransport.USB else wifi_settings(),
        )
    if action not in _ACTION_MODE or not isinstance(params, Mapping):
        raise ValueError("reviewed load action and parameters required")
    mode = _ACTION_MODE[action]
    target = params[_ACTION_TARGET[action]]
    cutoff = params["cutoff_v"]
    if reader.transport is CandidateTransport.USB:
        raw = bytearray(usb_settings())
        struct.pack_into(">f", raw, 4, target)
        struct.pack_into(">f", raw, 20, cutoff)
        raw[48] = _USB_MODE[mode]
        return reader.parse(usb_live(), bytes(raw))
    settings = wifi_settings()
    settings.update({
        "108": mode, "109": int(target * 100),
        "112": int(cutoff * 100),
    })
    return reader.parse(wifi_live(), settings)


def fake_settings_match(candidate: ProtocolCandidate, action: str | None,
                        params: Mapping | None) -> bool:
    """Pure assertable fixture-readback predicate; no actuator permission."""
    setting = candidate.settings
    if setting is None:
        return False
    if action is None:
        return setting.mode is not None and setting.mode.value == "CC"
    if action not in _ACTION_MODE or not isinstance(params, Mapping):
        return False
    mode = _ACTION_MODE[action]
    target = params[_ACTION_TARGET[action]]
    cutoff = params["cutoff_v"]
    return (
        setting.mode is not None
        and setting.mode.value == mode
        and setting.target is not None
        and abs(setting.target - target) <= 1e-5
        and setting.cutoff_v is not None
        and setting.cutoff_v >= cutoff
        and abs(setting.cutoff_v - cutoff) <= 1e-5
    )
