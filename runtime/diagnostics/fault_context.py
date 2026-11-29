"""Battery-specific diagnostic facts and the established score report."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, FrozenSet, Optional, Tuple, TYPE_CHECKING
from .models import DiagnosticAuthority, DiagnosticHypothesis, DiagnosticLevel

if TYPE_CHECKING:
    from battery_diagnostics import SpecificGravityAssessment


@dataclass(frozen=True)
class BatteryFaultContext:
    """Independent diagnostic evidence collected around one physical battery.

    Rested OCV is strong cell-fault evidence only when the battery was known fully
    charged and isolated from external loads. A first SG imbalance is not a failed-cell
    verdict: flooded-battery manufacturers use that finding as a reason to perform
    corrective equalization and retest. Persistence after that corrective path is a
    qualitatively stronger signal.
    """

    legacy_risk_score: int = 0
    legacy_risk_status: str = "stable"
    rested_ocv_v: Optional[float] = None
    fully_charged_before_rest: bool = False
    battery_isolated_during_rest: bool = False
    relaxation_drop_1h_v: Optional[float] = None
    relaxation_drop_12h_v: Optional[float] = None
    specific_gravity: Optional[SpecificGravityAssessment] = None
    sg_persisted_after_corrective_equalization: bool = False
    recovery_attempts: int = 0
    recovery_response_improved: Optional[bool] = None
    abnormal_thermal_response: bool = False
    external_failed_cell_confirmed: bool = False
    external_load_test_failed: bool = False
    dynamic_loop_worsened: bool = False
    charger_path_suspected: bool = False


@dataclass(frozen=True)
class HypothesisEvidence:
    hypothesis: DiagnosticHypothesis
    score: int
    level: DiagnosticLevel
    reasons: Tuple[str, ...]


@dataclass(frozen=True)
class BatteryFaultAssessment:
    hypotheses: Dict[DiagnosticHypothesis, HypothesisEvidence]
    authority: DiagnosticAuthority
    authority_reasons: Tuple[str, ...]
    independent_cell_fault_classes: FrozenSet[str]

    def evidence(self, hypothesis: DiagnosticHypothesis) -> HypothesisEvidence:
        return self.hypotheses[hypothesis]


@dataclass(frozen=True)
class FaultFindings:
    """Intermediate findings, no authority and no probabilistic calibration."""
    hypotheses: Dict[DiagnosticHypothesis, HypothesisEvidence]
    independent_cell_fault_classes: FrozenSet[str]
