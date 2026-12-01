"""One production gate for executing an already-decided controller action batch.

A terminal NORMAL completion becomes stage DONE before the physical OFF is
attempted. DONE is *not* an idle physical-output guarantee. The action marker
must reach the existing ExecutionPort even though controller.is_active=False.
No actuator, stage owner, second journal, resume authority or new timing.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def requires_charge_action_dispatch(*, controller_active: bool,
                                    actions: Mapping[str, Any]) -> bool:
    """Preserve normal active-stage behavior; force terminal OFF proof path.

    Malformed marker values must be forwarded to the existing ExecutionPort
    for OFF containment and quarantine rather than silently ignored.
    """
    if type(controller_active) is not bool or not isinstance(actions, Mapping):
        raise ValueError("charge_dispatch_gate_typed_inputs_required")
    return controller_active or "normal_completion_off_proof_required" in actions


__all__ = ["requires_charge_action_dispatch"]
