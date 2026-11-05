"""User-facing MAIN Guard containment evidence; no device or Telegram imports."""
from __future__ import annotations

from typing import Any


def _readback(value: Any) -> str:
    if type(value) in (int, float):
        import math
        if math.isfinite(float(value)):
            return f"{float(value):.2f}"
    return "неизвестно"


def format_main_guard_containment_alert(outcome: Any) -> str:
    """Describe failed Iset/OCP confirmation without falsely claiming OFF.

    The exact diagnostic remains in the durable service/charge journals.
    This bounded message intentionally never embeds arbitrary exception text.
    """
    if getattr(outcome, "verified", False):
        raise ValueError("a verified reduction is not a containment incident")
    reason = str(getattr(outcome, "reason", ""))
    info = getattr(outcome, "diagnostic", None)
    info = info if isinstance(info, dict) else {}
    known_ocp = "OCP_readback_mismatch" in reason
    title = ("MAIN Guard: подтверждение OCP не получено"
             if known_ocp else "MAIN Guard: подтверждение ограничения тока не получено")
    off = ("Output OFF подтверждён" if getattr(outcome, "off_confirmed", False)
           else "Output OFF НЕ ПОДТВЕРЖДЁН — требуется немедленная проверка")
    details = ""
    if known_ocp:
        details = (
            "\nOCP: прочитано " + _readback(info.get("ocp_readback_a"))
            + " А, ожидалось " + _readback(info.get("ocp_expected_a")) + " А."
        )
    return (
        "🚨 ЗАРЯД ПРЕРВАН АВАРИЙНО (D084).\n"
        + title + ".\n"
        + off + "."
        + details + "\nАвтоматическое возобновление заблокировано."
        + "\nНе возобновляйте заряд до проверки причины и батареи."
    )


def main_guard_incident_payload(outcome: Any) -> dict[str, object]:
    """Bounded durable fault metadata, excluding arbitrary exception strings."""
    reason = str(getattr(outcome, "reason", ""))
    info = getattr(outcome, "diagnostic", None)
    info = info if isinstance(info, dict) else {}
    return {
        "reason_code": (
            "ocp_readback_mismatch" if "OCP_readback_mismatch" in reason
            else "iset_readback_mismatch" if "programmed_current_readback_mismatch" in reason
            else "main_guard_transaction_unconfirmed"
        ),
        "output_off_confirmed": bool(getattr(outcome, "off_confirmed", False)),
        "hardware_write_invoked": bool(getattr(outcome, "hardware_write_invoked", False)),
        "ocp_expected_a": _number(info.get("ocp_expected_a")),
        "ocp_readback_a": _number(info.get("ocp_readback_a")),
        "iset_target_a": _number(info.get("iset_target_a")),
        "iset_readback_a": _number(info.get("iset_readback_a")),
    }


def _number(value: Any) -> float | None:
    import math
    return float(value) if type(value) in (int, float) and math.isfinite(float(value)) else None
