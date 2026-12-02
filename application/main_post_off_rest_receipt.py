"""Provenance-only NORMAL terminal OFF receipt in the canonical session document.

The single ExecutionPort has already physically switched OFF and returned a
fresh Native R18 witness before this is called. No additional actuation,
independent REST completion authority, second file or session writer.
"""
from __future__ import annotations

import json
from math import isfinite
from pathlib import Path

from runtime.charge.session_atomic import WriteStatus, compare_replace_session
from runtime.charge.start_pending import SESSION_FILE

RECEIPT_KEY = "normal_terminal_off_observed_v1"


def persist_normal_terminal_off_observation(
    controller, *, witness: str, observed_at_s: float,
    session_file: str | Path = SESSION_FILE,
) -> bool:
    """CAS the exact existing DONE session; never create or replace another.

    False = optional passive REST provenance unavailable. It NEVER means that
    the hardware Output OFF transaction failed; the ExecutionPort owns that.
    """
    sid = getattr(controller, "_v2_trace_session_id", None)
    battery = getattr(controller, "_v2_battery_id", None)
    if (not isinstance(sid, str) or not sid.strip()
            or not isinstance(battery, str) or not battery.strip()
            or not isinstance(witness, str)
            or not witness.startswith("execution-port-off:")
            or type(observed_at_s) not in (int, float)
            or not isfinite(observed_at_s) or observed_at_s <= 0):
        return False
    path = Path(session_file)
    if path.is_symlink():
        return False
    try:
        raw = path.read_bytes()
        original = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, UnicodeError):
        return False
    if not isinstance(original, dict):
        return False
    if (original.get("stage") != "Done"
            or original.get("completion_kind") != "terminal"
            or original.get("output_intent") != "off"
            or original.get("terminal_session_id") != sid
            or original.get("v2_trace_session_id") != sid
            or original.get("v2_battery_id") != battery
            or original.get(RECEIPT_KEY) is not None
            or any(str(key).startswith("start_transaction_") and
                   key != "start_transaction_generation" for key in original)):
        return False
    saved = original.get("saved_at")
    if (type(saved) not in (int, float) or not isfinite(saved)
            or saved <= 0 or saved > observed_at_s
            or observed_at_s - saved > 600):
        return False
    revised = dict(original)
    revised[RECEIPT_KEY] = {
        "version": 1,
        "session_id": sid,
        "battery_id": battery,
        "source": "execution_port_native_r18_off",
        "off_witness": witness,
        "observed_at_s": float(observed_at_s),
        "model_full_charge_qualified": False,
        "postcharge_rest_qualified": False,
        "authorizes_next_stage": False,
    }
    status, _ = compare_replace_session(path, raw, revised, allow_nan=False)
    return status is WriteStatus.COMMITTED


__all__ = ["RECEIPT_KEY", "persist_normal_terminal_off_observation"]
