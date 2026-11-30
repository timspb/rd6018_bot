"""P09 negative-path containment through the existing physical output owner.

A successful OFF command/ACK is not proof of physical R18 OFF. This
module never grants a new startup or setting. It asks for immediate
emergency OFF, then, if the existing Native interface is present, asks
the canonical clearance owner for a post-command physical-off witness.
Any lack of an accepted witness remains UNKNOWN; no fake OFF approval.
"""
from __future__ import annotations

from application.operator_recovery_clearance import VerifiedOffEvidence


async def contain_and_confirm_existing_port(port) -> bool:
    try:
        await port.request_emergency_off()
    except Exception:
        # Always continue to inspect existing physical readback when possible.
        pass
    reader = getattr(getattr(port, "_execution_owner", None),
                     "get_native_physical_output_report", None)
    if not callable(reader):
        return False
    try:
        evidence = await port.request_verified_off_evidence()
        return isinstance(evidence, VerifiedOffEvidence)
    except Exception:
        return False
