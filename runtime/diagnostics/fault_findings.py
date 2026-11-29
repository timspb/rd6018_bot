"""Established Pb diagnostic scoring, separated from authority mapping.

Scores and thresholds are unchanged compatibility heuristics, not
probabilities or new scientifically validated physical limits.
"""
from __future__ import annotations
from typing import Dict
from .models import DiagnosticHypothesis, DiagnosticLevel
from .fault_context import BatteryFaultContext, HypothesisEvidence, FaultFindings

LEVEL_THRESHOLDS = (
    (80, DiagnosticLevel.HIGH),
    (60, DiagnosticLevel.PROBABLE),
    (35, DiagnosticLevel.VERIFY),
    (15, DiagnosticLevel.WATCH),
)


def _level(score: int) -> DiagnosticLevel:
    for threshold, level in LEVEL_THRESHOLDS:
        if score >= threshold:
            return level
    return DiagnosticLevel.NORMAL


def _bounded(value: int) -> int:
    return max(0, min(100, int(value)))


def assess_context_findings(context: BatteryFaultContext) -> FaultFindings:
    scores: Dict[DiagnosticHypothesis, int] = {h: 0 for h in DiagnosticHypothesis}
    reasons: Dict[DiagnosticHypothesis, list[str]] = {h: [] for h in DiagnosticHypothesis}
    cell_classes: set[str] = set()

    def add(hypothesis: DiagnosticHypothesis, points: int, reason: str) -> None:
        scores[hypothesis] = _bounded(scores[hypothesis] + points)
        reasons[hypothesis].append(reason)

    # Legacy risk is weak generic evidence only and never an independent confirmation.
    legacy = _bounded(context.legacy_risk_score)
    if legacy >= 70:
        add(DiagnosticHypothesis.CELL_FAULT, 10, "legacy_risk_high")
        add(DiagnosticHypothesis.CAPACITY_LOSS, 10, "legacy_risk_high")
    elif legacy >= 50:
        add(DiagnosticHypothesis.CELL_FAULT, 5, "legacy_risk_probable")
        add(DiagnosticHypothesis.CAPACITY_LOSS, 5, "legacy_risk_probable")

    # Approximate five-cell total-voltage pattern. Wide bounds deliberately avoid
    # pretending RD6018 is a laboratory per-cell analyzer.
    if (
        context.rested_ocv_v is not None
        and context.fully_charged_before_rest
        and context.battery_isolated_during_rest
    ):
        ocv = float(context.rested_ocv_v)
        if 9.8 <= ocv <= 11.4:
            add(DiagnosticHypothesis.CELL_FAULT, 65, "rested_isolated_ocv_five_cell_pattern")
            cell_classes.add("rested_ocv")
        elif ocv < 12.0:
            add(DiagnosticHypothesis.SELF_DISCHARGE, 30, "rested_isolated_ocv_low_after_full_charge")

    if context.relaxation_drop_1h_v is not None and context.battery_isolated_during_rest:
        drop = max(0.0, float(context.relaxation_drop_1h_v))
        if drop >= 0.50:
            add(DiagnosticHypothesis.SELF_DISCHARGE, 25, "rapid_isolated_1h_relaxation")
        elif drop >= 0.25:
            add(DiagnosticHypothesis.SELF_DISCHARGE, 10, "elevated_isolated_1h_relaxation")
    if context.relaxation_drop_12h_v is not None and context.battery_isolated_during_rest:
        drop = max(0.0, float(context.relaxation_drop_12h_v))
        if drop >= 0.75:
            add(DiagnosticHypothesis.SELF_DISCHARGE, 35, "large_isolated_12h_voltage_loss")
            cell_classes.add("self_discharge")
        elif drop >= 0.40:
            add(DiagnosticHypothesis.SELF_DISCHARGE, 20, "elevated_isolated_12h_voltage_loss")

    sg = context.specific_gravity
    if sg is not None:
        if sg.level is DiagnosticLevel.VERIFY:
            add(DiagnosticHypothesis.STRATIFICATION, 45, "specific_gravity_spread_requires_equalize_retest")
        if sg.low_outlier_cells:
            add(DiagnosticHypothesis.STRATIFICATION, 15, "specific_gravity_low_cell_outlier")
        if (
            context.sg_persisted_after_corrective_equalization
            and sg.spread is not None
            and sg.spread >= 0.030
            and sg.valid_cell_count == 6
        ):
            add(DiagnosticHypothesis.CELL_FAULT, 35, "sg_imbalance_persists_after_corrective_equalization")
            cell_classes.add("persistent_sg")

    if context.recovery_attempts >= 3:
        if context.recovery_response_improved is False:
            add(DiagnosticHypothesis.SULFATION, 20, "three_recovery_attempts_without_response")
            add(DiagnosticHypothesis.CAPACITY_LOSS, 20, "three_recovery_attempts_without_response")
            cell_classes.add("recovery_nonresponse")
        elif context.recovery_response_improved is True:
            add(DiagnosticHypothesis.SULFATION, 35, "recovery_response_improved")
            scores[DiagnosticHypothesis.CELL_FAULT] = max(
                0, scores[DiagnosticHypothesis.CELL_FAULT] - 20
            )
            reasons[DiagnosticHypothesis.CELL_FAULT].append("counterevidence_recovery_improved")

    if context.dynamic_loop_worsened:
        add(DiagnosticHypothesis.CAPACITY_LOSS, 15, "dynamic_loop_response_worsened")
        add(DiagnosticHypothesis.CHARGER_PATH, 15, "dynamic_loop_response_is_two_wire")

    if context.charger_path_suspected:
        add(DiagnosticHypothesis.CHARGER_PATH, 45, "charger_or_connection_path_suspected")
        scores[DiagnosticHypothesis.CELL_FAULT] = max(
            0, scores[DiagnosticHypothesis.CELL_FAULT] - 15
        )
        reasons[DiagnosticHypothesis.CELL_FAULT].append("counterevidence_charger_path")

    if context.abnormal_thermal_response:
        add(DiagnosticHypothesis.THERMAL_ABNORMALITY, 60, "abnormal_battery_thermal_response")
        add(DiagnosticHypothesis.CELL_FAULT, 20, "thermal_behavior_supports_cell_fault")
        cell_classes.add("thermal")

    if context.external_load_test_failed:
        add(DiagnosticHypothesis.CAPACITY_LOSS, 60, "external_load_test_failed")
        add(DiagnosticHypothesis.CELL_FAULT, 25, "external_load_test_supports_fault")
        cell_classes.add("load_test")

    if context.external_failed_cell_confirmed:
        add(DiagnosticHypothesis.CELL_FAULT, 100, "external_failed_cell_confirmed")
        cell_classes.add("external_confirmation")

    hypothesis_map: Dict[DiagnosticHypothesis, HypothesisEvidence] = {}
    for hypothesis in DiagnosticHypothesis:
        score = _bounded(scores[hypothesis])
        hypothesis_map[hypothesis] = HypothesisEvidence(
            hypothesis=hypothesis,
            score=score,
            level=_level(score),
            reasons=tuple(reasons[hypothesis]),
        )

    return FaultFindings(hypothesis_map, frozenset(cell_classes))
