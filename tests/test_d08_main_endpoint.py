"""D08 P3 MAIN endpoint: qualified Native CV, limits and real HMI status.

Only the accepted MAIN stage authority can complete the electrical profile.
No new setpoints, timed control loop, CAN/BW600 load or state store.
"""
import unittest
from unittest.mock import patch

from runtime.charge.decisions import AuthorityAction, AuthorityDecision
from runtime.charge.evidence.first_stage import FirstStageAssessment, FirstStageState
from runtime.charge.evidence.main_endpoint_assessment import (
    MainEndpointStatus, assess_main_endpoint,
)
from runtime.ui.components.main_endpoint_status import main_endpoint_stage_status


class MainEndpointPureTests(unittest.TestCase):
    def setUp(self):
        self.tail = FirstStageAssessment(
            FirstStageState.TAIL_READY, .003, .3, .004, True,
            "qualified CV tail")

    def observed(self, native=None, *, cv=True, cc=False, first=None, decision=None):
        return assess_main_endpoint(
            native=native, first_stage=first, is_cv=cv, is_cc=cc,
            decision=decision)

    def test_profile_end_requires_canonical_decision_and_qualified_tail(self):
        verified = {"eligible": True, "reason": "free_native_cv"}
        decision = AuthorityDecision(AuthorityAction.COMPLETE_NORMAL, "main_tail_hold_complete_normal")
        result = self.observed(verified, first=self.tail, decision=decision)
        self.assertEqual(result.status, MainEndpointStatus.PROFILE_COMPLETE)
        self.assertTrue(result.electrical_profile_complete)
        self.assertEqual(result.functional_status, "UNKNOWN")
        self.assertEqual(result.charge_state, "UNKNOWN")
        self.assertFalse(self.observed(verified, first=self.tail).electrical_profile_complete)
        self.assertEqual(self.observed(verified, first=self.tail).status,
                         MainEndpointStatus.CV_IN_PROGRESS)
        self.assertFalse(self.observed({"eligible": False, "reason": "current_at_limit_or_unknown"},
                           first=self.tail, decision=decision).electrical_profile_complete)
        self.assertFalse(self.observed(verified, decision=decision).electrical_profile_complete)

    def test_followup_reports_real_next_service_action_not_synthetic_soh(self):
        from runtime.charge.evidence.main_finish_followup import (
            MainFollowUp,assess_main_finish_followup,
        )
        for status,action in (
            (MainEndpointStatus.PROFILE_COMPLETE,MainFollowUp.VERIFY_FUNCTION),
            (MainEndpointStatus.CURRENT_LIMITED,MainFollowUp.REVIEW_CURRENT_LIMIT),
            (MainEndpointStatus.LIMIT_STOP,MainFollowUp.REVIEW_LIMIT_STOP),
            (MainEndpointStatus.DATA_INVALID,MainFollowUp.RECHECK_TELEMETRY),
            (MainEndpointStatus.SAFETY_STOP,MainFollowUp.REVIEW_SAFETY),
            (MainEndpointStatus.TRANSITION_REVIEW,MainFollowUp.REVIEW_STAGE_TRANSITION),
        ):
            with self.subTest(status=status):
                result=assess_main_finish_followup(status)
                self.assertEqual(result.next_step,action)
                self.assertEqual(result.functional_assessment,"UNKNOWN")
                self.assertEqual(result.electrical_profile_complete,
                                 status is MainEndpointStatus.PROFILE_COMPLETE)
                if status is MainEndpointStatus.PROFILE_COMPLETE:
                    self.assertEqual(result.manufacturer_finish,"MODEL_PROFILE_REQUIRED")
        with self.assertRaises(ValueError):
            assess_main_finish_followup("profile_complete")

    def test_false_tail_and_unproven_cv_never_finish_profile(self):
        statuses = (
            ("current_at_limit_or_unknown", MainEndpointStatus.CURRENT_LIMITED),
            ("native_sample_replayed", MainEndpointStatus.DATA_INVALID),
            ("mixed_native_epoch", MainEndpointStatus.DATA_INVALID),
            ("unqualified_native_field:current", MainEndpointStatus.DATA_INVALID),
            ("setpoint_or_output_transition", MainEndpointStatus.DATA_INVALID),
            ("native_sample_gap", MainEndpointStatus.DATA_INVALID),
        )
        for reason, status in statuses:
            with self.subTest(reason=reason):
                result = self.observed({"eligible": False, "reason": reason}, first=self.tail)
                self.assertEqual(result.status, status)
                self.assertFalse(result.free_cv_confirmed)
                self.assertFalse(result.electrical_profile_complete)
                self.assertEqual(result.functional_status, "UNKNOWN")

    def test_cc_and_unknown_do_not_use_cv_tail_criterion(self):
        from runtime.charge.evidence.first_stage import qualify_main_native
        from tests.test_d08_main_native_evidence import live
        for physical_on, expected in ((1, MainEndpointStatus.CC_IN_PROGRESS),
                                      (0, MainEndpointStatus.DATA_INVALID)):
            with self.subTest(output=physical_on):
                values = live(100, mode=1, output=physical_on)
                _, native = qualify_main_native(
                    values, previous=None, segment=("s", 1, 2, 0),
                    now_monotonic=101, target_v=14.7,
                    voltage=values["battery_voltage"], current=values["current"],
                    temperature=values["temp_ext"], is_cv=False, is_cc=True,
                    transition=False)
                self.assertTrue(native["native_fresh"])
                self.assertEqual(self.observed(native, cv=False, cc=True,
                                              first=self.tail).status, expected)
        self.assertEqual(self.observed(None, cv=False, cc=True).status,
                         MainEndpointStatus.UNKNOWN)
        self.assertEqual(self.observed(None).status, MainEndpointStatus.UNKNOWN)

    def test_stop_is_limited_or_unestablished_not_success(self):
        for reason, status in (
            ("main_timeout_normal_review", MainEndpointStatus.LIMIT_STOP),
            ("recovery_budget_exhausted_review", MainEndpointStatus.LIMIT_STOP),
            ("main_plateau_diagnostic_no_hv", MainEndpointStatus.TARGET_UNESTABLISHED),
            ("SAFETY_STOP", MainEndpointStatus.SAFETY_STOP),
        ):
            result = self.observed({"eligible": True, "reason": "free_native_cv"},
                first=self.tail, decision=AuthorityDecision(
                    AuthorityAction.STOP_AND_DIAGNOSE, reason))
            self.assertEqual(result.status, status, reason)
            self.assertFalse(result.electrical_profile_complete)

    def test_other_stage_transition_not_full_and_no_automatic_desulf_claim(self):
        for action in (
            AuthorityAction.ENTER_MIX, AuthorityAction.ENTER_DESULFATION,
            AuthorityAction.ADVANCE_AGM_STEP, AuthorityAction.COMPLETE_TO_SAFE_WAIT,
        ):
            result = self.observed({"eligible": True, "reason": "free_native_cv"},
                first=self.tail, decision=AuthorityDecision(action, "owner_transition"))
            self.assertEqual(result.status, MainEndpointStatus.TRANSITION_REVIEW)
            self.assertFalse(result.electrical_profile_complete)

    def test_hmi_invalid_cv_does_not_present_tail_countdown(self):
        data = {"main_endpoint": {"status": MainEndpointStatus.CURRENT_LIMITED.value}}
        self.assertIn("Iset", main_endpoint_stage_status(
            data, stage="Main Charge", regulator="CV", telemetry_stale=False))
        data["main_endpoint"] = {"status": MainEndpointStatus.DATA_INVALID.value}
        self.assertIn("достоверность", main_endpoint_stage_status(
            data, stage="Main Charge", regulator="CV", telemetry_stale=False))
        self.assertIsNone(main_endpoint_stage_status(
            data, stage="Main Charge", regulator="CC", telemetry_stale=False))
        self.assertIsNone(main_endpoint_stage_status(
            data, stage="Main Charge", regulator="CV", telemetry_stale=True))


class NormalFinishPracticalIntegrationTests(unittest.TestCase):
    def test_existing_terminal_off_records_next_service_and_model_finish_gap(self):
        from types import SimpleNamespace
        from runtime.charge.runtime.normal_completion import complete_normal_charge
        from runtime.charge.terminal_intent import DONE_OUTPUT_OFF

        class Host:
            current_stage="Main Charge"
            STAGE_DONE="Done"
            stage_start_time=100.
            _stage_start_ah=0.
            _recovery_safe_wait=None
            _final_safe_wait=None
            finish_timer_start=200.
            _main_sample_evidence=SimpleNamespace(reset=lambda:None)
            saved=None

            def _clear_restored_targets(self):
                pass

            def _save_session(self,*args,**kwargs):
                self.saved=(args,kwargs)

        host=Host()
        actions={}
        complete_normal_charge(host,actions=actions,now=200.,
            voltage=14.6,current=.25,temp=25.,ah=2.,
            reason="synthetic qualified free CV tail")
        self.assertEqual(host.current_stage,"Done")
        self.assertTrue(actions["turn_off"])
        self.assertIs(actions["normal_completion_off_proof_required"],True)
        self.assertEqual(actions["log_event"],"NORMAL_MAIN_ENDPOINT_OFF_REQUESTED")
        self.assertEqual(actions["service_followup"]["next_step"],"VERIFY_FUNCTION")
        self.assertEqual(actions["service_followup"]["manufacturer_finish"],
                         "MODEL_PROFILE_REQUIRED")
        self.assertIn("service_next=VERIFY_FUNCTION",actions["log_event_sub"])
        self.assertIn("manufacturer_finish=MODEL_PROFILE_REQUIRED",actions["log_event_sub"])
        self.assertEqual(host.saved[1]["terminal_request"].output_intent,DONE_OUTPUT_OFF)
        self.assertNotIn("turn_on",actions)
        self.assertNotIn("set_voltage",actions)


class MainEndpointLiveTickTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_tick_clipped_cv_is_reported_without_actuator_change(self):
        from charge_controller import ManagedChargeController
        from application.charge_session_tick import run_charge_session_tick
        from tests.test_charge_controller_authority import FixedRuntime, analysis_at
        from tests.test_d08_main_native_evidence import live
        from pb_domain import ChargeIntent

        host = ManagedChargeController(object())
        host.current_stage = host.STAGE_MAIN
        host.battery_type = "Ca/Ca"
        host.ah_capacity = 72
        host._v2_intent = ChargeIntent.NORMAL
        host._v2_target_voltage_v = 14.7
        host.stage_start_time = 1000
        host.total_start_time = 1000
        host._last_known_output_on = True
        host._v2_runtime = FixedRuntime(analysis_at(
            14000, voltage=14.7, current=.2,
            current_min=.2, seconds_since_min=4*3600))
        with patch("application.charge_session_tick.time.time", return_value=14000), patch(
             "application.charge_session_tick.time.monotonic", return_value=131):
            actions = await run_charge_session_tick(
                host, 14.7, .2, 25., True, 1., True,
                is_cc=False, native_live=live(130, iset=.2))
        endpoint = actions["recovery_shadow"]["trace_point"]["main_endpoint"]
        self.assertEqual(endpoint["status"], MainEndpointStatus.CURRENT_LIMITED.value)
        self.assertFalse(endpoint["electrical_profile_complete"])
        self.assertEqual(endpoint["functional_status"], "UNKNOWN")
        self.assertEqual(endpoint["service_followup"]["next_step"],
                         "REVIEW_CURRENT_LIMIT")
        self.assertEqual(endpoint["service_followup"]["manufacturer_finish"],
                         "NOT_EVALUATED")
        self.assertNotIn("turn_off", actions)
        self.assertEqual(host.ui_support_snapshot()["main_endpoint"]["status"],
                         MainEndpointStatus.CURRENT_LIMITED.value)

    async def test_advisory_exception_cannot_change_existing_owner_decision(self):
        from application.main_endpoint_projection import project_main_endpoint
        from types import SimpleNamespace
        host = SimpleNamespace()
        class Broken(dict):
            def get(self, *args):
                raise RuntimeError("synthetic analytics fault")
        with self.assertLogs("application.main_endpoint_projection", level="ERROR"):
            report = project_main_endpoint(
                host, native=Broken(), first_stage=None,
                decision=None, is_cv=True, is_cc=False)
        self.assertEqual(report["status"], "unknown")
        self.assertIsNone(host._main_endpoint_latest)


class MainEndpointUiIntegrationTests(unittest.TestCase):
    def test_actual_auto_stage_projection_shows_clipped_cv_not_imin(self):
        from types import SimpleNamespace as NS
        from runtime.ui.components.hmi_auto_stage_progress import auto_stage_progress
        controller = NS(ui_support_snapshot=lambda: {
            "runtime_evidence_available": True,
            "metrics": {"current_min_a": .16, "main_stable_hold_s": 11000.,
                        "main_stability_status": "holding"},
            "main_endpoint": {"status": "current_limited"},
        })
        _, status, _ = auto_stage_progress(
            NS(), controller, {"current": .16, "battery_voltage": 14.7},
            stage="Main Charge", regulator="CV", telemetry_stale=False,
            battery_type="EFB", capacity=72., now_s=lambda: 14000.)
        self.assertIn("Iset", status)
        self.assertNotIn("Imin", status)

    def test_invalid_endpoint_cannot_break_missing_snapshot_or_stale_telemetry(self):
        from types import SimpleNamespace as NS
        from runtime.ui.components.hmi_auto_stage_progress import auto_stage_progress
        controller = NS(ui_support_snapshot=lambda: None)
        progress, status, _ = auto_stage_progress(
            NS(), controller, {}, stage="Main Charge", regulator="CV",
            telemetry_stale=False, battery_type="AGM", capacity=70.,
            now_s=lambda: 14000.)
        self.assertEqual((progress, status), ("", ""))
        controller = NS(ui_support_snapshot=lambda:{
            "main_endpoint": {"status": "current_limited"},
        })
        _, status, _ = auto_stage_progress(
            NS(), controller, {}, stage="Main Charge", regulator="CV",
            telemetry_stale=True, battery_type="AGM", capacity=70.,
            now_s=lambda: 14000.)
        self.assertNotIn("Iset", status)


class MainEndpointNonblockingTests(unittest.IsolatedAsyncioTestCase):
    async def test_projection_exception_is_not_a_main_stop(self):
        from charge_controller import ManagedChargeController
        from application.charge_session_tick import run_charge_session_tick
        from tests.test_charge_controller_authority import FixedRuntime, analysis_at
        from tests.test_d08_main_native_evidence import live
        from pb_domain import ChargeIntent

        host = ManagedChargeController(object())
        host.current_stage = host.STAGE_MAIN
        host.battery_type = "Ca/Ca"
        host.ah_capacity = 72
        host._v2_intent = ChargeIntent.NORMAL
        host._v2_target_voltage_v = 14.7
        host.stage_start_time = 1000
        host.total_start_time = 1000
        host._last_known_output_on = True
        host._v2_runtime = FixedRuntime(analysis_at(
            14000, voltage=14.7, current=.2,
            current_min=.2, seconds_since_min=4*3600))
        with patch("application.main_endpoint_projection.project_main_endpoint",
                   side_effect=RuntimeError("synthetic optional analysis fault")), patch(
             "application.charge_session_tick.time.time", return_value=14000), patch(
             "application.charge_session_tick.time.monotonic", return_value=131):
            actions = await run_charge_session_tick(
                host, 14.7, .2, 25., True, 1., True,
                is_cc=False, native_live=live(130, iset=.2))
        self.assertEqual(host.current_stage, host.STAGE_MAIN)
        self.assertNotIn("turn_off", actions)
        self.assertNotIn("emergency_stop", actions)
        endpoint = actions["recovery_shadow"]["trace_point"]["main_endpoint"]
        self.assertEqual(endpoint["status"], "unknown")
        self.assertFalse(endpoint["electrical_profile_complete"])

    def test_ui_importable_but_unavailable_projection_keeps_normal_status(self):
        from types import SimpleNamespace as NS
        from runtime.ui.components.hmi_auto_stage_progress import auto_stage_progress
        with patch("runtime.ui.components.main_endpoint_status.main_endpoint_stage_status",
                   side_effect=RuntimeError("synthetic UI analysis fault")):
            progress, status, _ = auto_stage_progress(
                NS(), NS(ui_support_snapshot=lambda: {"runtime_evidence_available": False}),
                {}, stage="Main Charge", regulator="CV", telemetry_stale=False,
                battery_type="EFB", capacity=72., now_s=lambda: 14000.)
        self.assertEqual(progress, "")
        self.assertTrue(status)
