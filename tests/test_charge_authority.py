import unittest

from runtime.charge.evidence.first_stage import FirstStageAssessment, FirstStageState
from pb_domain import ChargeIntent
from recovery_policy import RecoveryDecision
from runtime.charge.decisions import AuthorityAction
from runtime.charge.strategy.main_authority import decide_main_transition
from runtime.charge.strategy.mix import decide_mix_transition


def assessment(state, *, c_rate=0.004, threshold=0.28):
    return FirstStageAssessment(
        state=state,
        current_c_rate=c_rate,
        tail_threshold_a=threshold,
        tail_threshold_c=0.004,
        near_target=True,
        reason=state.value,
    )


def main_decision(**overrides):
    params = dict(
        profile="EFB",
        intent=ChargeIntent.RECOVERY,
        first_stage=assessment(FirstStageState.BULK_OR_TAPER),
        policy_decision=RecoveryDecision.CONTINUE,
        seconds_since_current_min=None,
        required_tail_hold_s=3 * 3600,
        desulf_attempts=0,
        max_desulf_attempts=3,
    )
    params.update(overrides)
    return decide_main_transition(**params)


class V2MainAuthorityTests(unittest.TestCase):
    def test_unsafe_evidence_precedes_timeout(self):
        for state in (FirstStageState.TELEMETRY_INVALID, FirstStageState.THERMALLY_UNSTABLE, FirstStageState.VOLTAGE_UNSTABLE):
            with self.subTest(state=state):
                result = main_decision(first_stage=assessment(state), main_elapsed_s=100, main_limit_s=100)
                self.assertEqual(result.action, AuthorityAction.STOP_AND_DIAGNOSE)
                self.assertEqual(result.reason, f"main_{state.value}")

    def test_normal_plateau_never_enters_recovery(self):
        result = main_decision(intent=ChargeIntent.NORMAL,
                               first_stage=assessment(FirstStageState.STUCK_PLATEAU))
        self.assertEqual(result.action, AuthorityAction.CONTINUE)

    def test_diagnostic_plateau_never_creates_hv(self):
        result = main_decision(
            intent=ChargeIntent.DIAGNOSTIC,
            first_stage=assessment(FirstStageState.STUCK_PLATEAU),
        )
        self.assertEqual(result.action, AuthorityAction.STOP_AND_DIAGNOSE)

    def test_recovery_confirmed_plateau_is_not_blocked_by_c_rate_alone(self):
        result = main_decision(
            intent=ChargeIntent.RECOVERY,
            first_stage=assessment(FirstStageState.STUCK_PLATEAU, c_rate=0.018),
            desulf_attempts=1,
        )
        self.assertEqual(result.action, AuthorityAction.ENTER_DESULFATION)

    def test_ca_efb_recovery_budget_is_session_wide_then_review(self):
        for attempts in (0, 1, 2):
            result = main_decision(
                profile="Ca/Ca",
                first_stage=assessment(FirstStageState.STUCK_PLATEAU),
                desulf_attempts=attempts,
            )
            self.assertEqual(result.action, AuthorityAction.ENTER_DESULFATION)
        exhausted = main_decision(
            profile="Ca/Ca",
            first_stage=assessment(FirstStageState.STUCK_PLATEAU),
            desulf_attempts=3,
        )
        self.assertEqual(exhausted.action, AuthorityAction.STOP_AND_DIAGNOSE)

    def test_agm_budget_is_four_session_wide_then_review(self):
        for attempts in (0, 1, 2, 3):
            result = main_decision(
                profile="AGM",
                first_stage=assessment(FirstStageState.STUCK_PLATEAU),
                required_tail_hold_s=2 * 3600,
                desulf_attempts=attempts,
                max_desulf_attempts=4,
            )
            self.assertEqual(result.action, AuthorityAction.ENTER_DESULFATION)
        exhausted = main_decision(
            profile="AGM",
            first_stage=assessment(FirstStageState.STUCK_PLATEAU),
            required_tail_hold_s=2 * 3600,
            desulf_attempts=4,
            max_desulf_attempts=4,
        )
        self.assertEqual(exhausted.action, AuthorityAction.STOP_AND_DIAGNOSE)
        self.assertEqual(exhausted.reason, "recovery_budget_exhausted_review")

    def test_efb_recovery_tail_requires_independent_mix_objective(self):
        tail = assessment(FirstStageState.TAIL_READY, threshold=0.32)
        for age in (0, 60, 3 * 3600 - 1):
            decision = main_decision(first_stage=tail, seconds_since_current_min=age)
            self.assertEqual(decision.action, AuthorityAction.CONTINUE)
        decision = main_decision(first_stage=tail, seconds_since_current_min=3 * 3600)
        self.assertEqual(decision.action, AuthorityAction.STOP_AND_DIAGNOSE)
        self.assertEqual(decision.reason, "main_tail_mix_objective_unestablished")
        from runtime.charge.evidence.service_assessment import MixObjective
        # Invalid review identities are rejected at construction, before
        # reaching MAIN. Incomplete but well-typed objectives reach MAIN and
        # must independently produce STOP_AND_DIAGNOSE.
        with self.assertRaises(ValueError):
            MixObjective("EFB", "", True, True, True)
        for basis in (MixObjective("EFB", "test", False, True, True),
                      MixObjective("Ca/Ca", "test", True, True, True),
                      MixObjective("EFB", "test", True, False, True),
                      MixObjective("EFB", "test", True, True, False)):
            self.assertEqual(main_decision(first_stage=tail, seconds_since_current_min=3*3600,
                                          mix_objective=basis).action, AuthorityAction.STOP_AND_DIAGNOSE)
        basis = MixObjective("EFB", "synthetic independent objective", True, True, True)
        self.assertEqual(main_decision(first_stage=tail, seconds_since_current_min=3*3600,
                                      mix_objective=basis).action, AuthorityAction.ENTER_MIX)
        self.assertEqual(main_decision(first_stage=tail, seconds_since_current_min=3*3600,
                                      mix_objective=basis, main_elapsed_s=72*3600,
                                      main_limit_s=72*3600).action, AuthorityAction.STOP_AND_DIAGNOSE)
        self.assertEqual(main_decision(first_stage=tail, seconds_since_current_min=3*3600,
                                      mix_objective=basis, policy_decision=RecoveryDecision.HOLD_OUTPUT_OFF).action,
                         AuthorityAction.STOP_AND_DIAGNOSE)

    def test_new_confirmed_imin_restores_full_three_hour_wait(self):
        tail = assessment(FirstStageState.TAIL_READY, threshold=0.32)
        before = main_decision(first_stage=tail, seconds_since_current_min=3 * 3600)
        after = main_decision(first_stage=tail, seconds_since_current_min=0)
        self.assertEqual(before.action, AuthorityAction.STOP_AND_DIAGNOSE)
        self.assertEqual(after.action, AuthorityAction.CONTINUE)

    def test_tail_clock_cannot_override_unsafe_evidence_or_normal_intent(self):
        tail = assessment(FirstStageState.TAIL_READY)
        self.assertEqual(main_decision(first_stage=tail, seconds_since_current_min=3*3600,
                         policy_decision=RecoveryDecision.HOLD_OUTPUT_OFF).action,
                         AuthorityAction.STOP_AND_DIAGNOSE)
        self.assertEqual(main_decision(first_stage=tail, seconds_since_current_min=3*3600,
                         intent=ChargeIntent.NORMAL).action, AuthorityAction.COMPLETE_NORMAL)
        self.assertEqual(main_decision(first_stage=assessment(FirstStageState.BULK_OR_TAPER),
                         seconds_since_current_min=3*3600).action, AuthorityAction.CONTINUE)

    def test_tail_hold_advances_agm_steps_before_final_mix(self):
        result = main_decision(
            profile="AGM",
            first_stage=assessment(FirstStageState.TAIL_READY),
            seconds_since_current_min=2 * 3600,
            required_tail_hold_s=2 * 3600,
            agm_stage_idx=1,
            agm_stage_count=4,
            max_desulf_attempts=4,
        )
        self.assertEqual(result.action, AuthorityAction.ADVANCE_AGM_STEP)

    def test_normal_final_tail_completes_without_mix(self):
        result = main_decision(
            intent=ChargeIntent.NORMAL,
            profile="AGM",
            first_stage=assessment(FirstStageState.TAIL_READY),
            seconds_since_current_min=2 * 3600,
            required_tail_hold_s=2 * 3600,
            agm_stage_idx=3,
            agm_stage_count=4,
            max_desulf_attempts=4,
        )
        self.assertEqual(result.action, AuthorityAction.COMPLETE_NORMAL)

    def test_diagnostic_final_tail_finishes_without_mix(self):
        result = main_decision(
            profile="AGM",
            intent=ChargeIntent.DIAGNOSTIC,
            first_stage=assessment(FirstStageState.TAIL_READY),
            seconds_since_current_min=2 * 3600,
            required_tail_hold_s=2 * 3600,
            agm_stage_idx=3,
            agm_stage_count=4,
            max_desulf_attempts=4,
        )
        self.assertEqual(result.action, AuthorityAction.COMPLETE_TO_SAFE_WAIT)

    def test_ca_efb_72h_fallback_requires_review(self):
        result = main_decision(
            first_stage=None,
            main_elapsed_s=72 * 3600,
            main_limit_s=72 * 3600,
            current_a=0.8,
            is_cv=True,
        )
        self.assertEqual(result.action, AuthorityAction.STOP_AND_DIAGNOSE)
        self.assertEqual(result.reason, "main_timeout_recovery_review")

    def test_diagnostic_72h_fallback_never_enters_hv(self):
        result = main_decision(
            intent=ChargeIntent.DIAGNOSTIC,
            first_stage=None,
            main_elapsed_s=72 * 3600,
            main_limit_s=72 * 3600,
            current_a=0.2,
            is_cv=True,
        )
        self.assertEqual(result.action, AuthorityAction.STOP_AND_DIAGNOSE)

    def test_agm_72h_timeout_requires_review_even_with_low_cv_current(self):
        ok = main_decision(
            profile="AGM",
            first_stage=None,
            required_tail_hold_s=2 * 3600,
            max_desulf_attempts=4,
            main_elapsed_s=72 * 3600,
            main_limit_s=72 * 3600,
            current_a=0.2,
            is_cv=True,
        )
        self.assertEqual(ok.action, AuthorityAction.STOP_AND_DIAGNOSE)
        high = main_decision(
            profile="AGM",
            first_stage=None,
            required_tail_hold_s=2 * 3600,
            max_desulf_attempts=4,
            main_elapsed_s=72 * 3600,
            main_limit_s=72 * 3600,
            current_a=0.21,
            is_cv=True,
        )
        self.assertEqual(high.action, AuthorityAction.STOP_AND_DIAGNOSE)
        not_cv = main_decision(
            profile="AGM",
            first_stage=None,
            required_tail_hold_s=2 * 3600,
            max_desulf_attempts=4,
            main_elapsed_s=72 * 3600,
            main_limit_s=72 * 3600,
            current_a=0.1,
            is_cv=False,
        )
        self.assertEqual(not_cv.action, AuthorityAction.STOP_AND_DIAGNOSE)

    def test_thermal_policy_always_beats_hv(self):
        result = main_decision(
            first_stage=assessment(FirstStageState.TAIL_READY),
            policy_decision=RecoveryDecision.PAUSE_THERMAL,
            seconds_since_current_min=10 * 3600,
            main_elapsed_s=80 * 3600,
            main_limit_s=72 * 3600,
        )
        self.assertEqual(result.action, AuthorityAction.STOP_AND_DIAGNOSE)


class V2MixAuthorityTests(unittest.TestCase):
    def test_finish_evidence_starts_hold_not_immediate_completion(self):
        result = decide_mix_transition(
            profile="EFB",
            policy_decision=RecoveryDecision.FINISH_STAGE,
            active_elapsed_s=3 * 3600,
            authority_limit_s=10 * 3600,
            finish_hold_started_at=None,
            now_s=10000,
            finish_hold_s=2 * 3600,
        )
        self.assertEqual(result.action, AuthorityAction.START_FINISH_HOLD)

    def test_active_finish_hold_owns_completion_past_profile_deadline(self):
        result = decide_mix_transition(
            profile="EFB",
            policy_decision=RecoveryDecision.CONTINUE,
            active_elapsed_s=21 * 3600,
            authority_limit_s=20 * 3600,
            finish_hold_started_at=1000,
            now_s=1000 + 3600,
            finish_hold_s=2 * 3600,
        )
        self.assertEqual(result.action, AuthorityAction.CONTINUE)

    def test_hold_completes_after_two_hours(self):
        result = decide_mix_transition(
            profile="EFB",
            policy_decision=RecoveryDecision.CONTINUE,
            active_elapsed_s=21 * 3600,
            authority_limit_s=20 * 3600,
            finish_hold_started_at=1000,
            now_s=1000 + 2 * 3600,
            finish_hold_s=2 * 3600,
        )
        self.assertEqual(result.action, AuthorityAction.COMPLETE_TO_SAFE_WAIT)

    def test_profile_window_is_fault_boundary_without_finish_hold(self):
        result = decide_mix_transition(
            profile="EFB",
            policy_decision=RecoveryDecision.CONTINUE,
            active_elapsed_s=20 * 3600,
            authority_limit_s=20 * 3600,
            finish_hold_started_at=None,
            now_s=1000,
            finish_hold_s=2 * 3600,
        )
        self.assertEqual(result.action, AuthorityAction.STOP_AND_DIAGNOSE)
        self.assertEqual(result.reason, "MIX_TIMEOUT")


if __name__ == "__main__":
    unittest.main()
