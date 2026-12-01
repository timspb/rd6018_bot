"""Read-only D08 terminal evidence for D18 battery-service interpretation.

The existing ExecutionPort owns Output OFF. A verified electrical MAIN
completion is not a reviewed model-specific full charge, diagnostic REST,
SOC measurement or capacity-preparation certificate. No new executor or state.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from application.execution_port import ControllerActionExecutionResult


@dataclass(frozen=True)
class ServiceChargeTerminalEvidence:
    electrical_main_ended: bool
    rd_physical_off_confirmed: bool
    off_witness_reference: str
    model_full_charge_qualified: bool = False
    postcharge_rest_qualified: bool = False
    authorizes_next_stage: bool = False

    def __post_init__(self):
        if (type(self.electrical_main_ended) is not bool
                or type(self.rd_physical_off_confirmed) is not bool
                or not isinstance(self.off_witness_reference, str)
                or not self.off_witness_reference.startswith("execution-port-off:")
                or self.rd_physical_off_confirmed is not True
                or self.electrical_main_ended is not True
                or self.model_full_charge_qualified is not False
                or self.postcharge_rest_qualified is not False
                or self.authorizes_next_stage is not False):
            raise ValueError("d08_terminal_evidence_cannot_certify_full_charge")


def project_verified_normal_terminal(
    actions: Mapping[str, Any],
    execution: ControllerActionExecutionResult,
) -> ServiceChargeTerminalEvidence | None:
    """Consume the exact completed physical action, never an OFF request."""
    if (not isinstance(actions, Mapping)
            or not isinstance(execution, ControllerActionExecutionResult)
            or actions.get("turn_off") is not True
            or actions.get("normal_completion_off_proof_required") is not True
            or actions.get("log_event") != "NORMAL_MAIN_ENDPOINT_OFF_REQUESTED"
            or any(actions.get(key) for key in ("turn_on", "set_voltage",
                                                "set_current", "verified_enable_transition"))
            or execution.enabled is True
            or execution.final_verification_failed is True
            or execution.normal_completion_off_confirmed is not True):
        return None
    witness = execution.normal_completion_off_evidence_id
    if not isinstance(witness, str) or not witness.startswith("execution-port-off:"):
        return None
    return ServiceChargeTerminalEvidence(True, True, witness)


__all__ = ["ServiceChargeTerminalEvidence", "project_verified_normal_terminal"]
