"""D08 P4: old executor stops DESULF on independent adverse evidence.

No physical controller or new power setpoints. All windows and comparisons
are synthetic; they prove only the software contract, not battery repair.
"""
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

from application.charge_session_tick import run_charge_session_tick
from pb_domain import ChargeIntent
from recovery_policy import RecoveryDecision, RecoveryDecisionResult
from runtime.charge.evidence.analytical_conclusion import project_observation
from runtime.charge.evidence.desulf_response_assessment import (
    DesulfResponseStatus, assess_desulf_response,
)
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, FunctionalResult, UsefulEffect,
)
from recovery_session import RecoveryTracePoint
from signal_analyzer import SignalEvent
from tests.test_desulfation_ownership_cutover import (
    DesulfationOwnershipCutoverTests, FixedRuntime, analysis_at,
)


def policy(signal: RecoveryDecision) -> RecoveryDecisionResult:
    return RecoveryDecisionResult(signal, "synthetic_owner", frozenset())


def comparable(*, session="session-cutover", battery="battery", timestamp=11000.,
               effect=UsefulEffect.INSUFFICIENT, reference="reference:comparable:test"):
    point=RecoveryTracePoint(timestamp_s=timestamp,stage="Desulfation",
                             voltage_v=16.3,current_a=.5,temp_c=25.,
                             is_cv=True,is_cc=False,target_voltage_v=16.3,ah=12.)
    observation=project_observation(
        point, session_id=session, battery_id=battery, output_on=True,
        native_fresh=True, comparable_window=True,
        signals=analysis_at(timestamp,voltage=16.3,current=.5),
        functional=FunctionalResult(effect=effect,effect_reference=reference))
    return observation


class DesulfResponsePureTests(unittest.TestCase):
    def assess(self, signal=RecoveryDecision.CONTINUE, *, conclusion=None,
               session="session-cutover", battery="battery", timestamp=11000.):
        return assess_desulf_response(
            decision=policy(signal),conclusion=conclusion,
            session_id=session,battery_id=battery,timestamp_s=timestamp)

    def test_scientific_next_step_chooses_existing_actions_not_new_numeric_target(self):
        from runtime.charge.evidence.desulf_next_action import (
            assess_desulf_next_step,DesulfNextAction,
        )
        cases=(
            ({"desulf_response":{"status":"phase_signal_only"}},False,
             DesulfNextAction.COMPARE_RESPONSE),
            ({"desulf_response":{"status":"observe"}},False,
             DesulfNextAction.OBSERVE_REVIEWED_PHASE),
            ({"desulf_workpoint":{"action":"LOWER_CURRENT"}},False,
             DesulfNextAction.REVIEW_CURRENT_REDUCTION),
            ({"desulf_response":{"status":"observe"}},True,
             DesulfNextAction.OBSERVE_RELAXATION),
            ({"turn_off":True},False,DesulfNextAction.STOP_AND_REVIEW),
            ({"p11_diagnostic_pause":{"action":"TERMINAL_OFF_REVIEW"}},False,
             DesulfNextAction.DIAGNOSTIC_OFF),
        )
        for actions,transition,expected in cases:
            with self.subTest(expected=expected):
                result=assess_desulf_next_step(actions,
                    transitioned_to_safe_wait=transition)
                self.assertEqual(result.next_action,expected)
                self.assertFalse(result.metadata()["actuator_authority"])
                self.assertNotIn("target_current_a",result.metadata())
                self.assertNotIn("target_voltage_v",result.metadata())

    def test_existing_analyzer_unsafe_states_stop_without_new_stage_owner(self):
        cases=((RecoveryDecision.HOLD_OUTPUT_OFF,DesulfResponseStatus.DATA_INVALID),
               (RecoveryDecision.PAUSE_THERMAL,DesulfResponseStatus.THERMAL_STOP),
               (RecoveryDecision.REST_AND_DIAGNOSE,DesulfResponseStatus.CONTRADICTION_STOP))
        for signal,status in cases:
            with self.subTest(signal=signal):
                result=self.assess(signal)
                self.assertEqual(result.status,status)
                self.assertTrue(result.stop_requested)
                self.assertEqual(result.useful_effect,"UNKNOWN")
                self.assertNotIn("target",result.metadata())
                self.assertEqual(result.metadata()["actuator_owner"],"existing_desulfation_stage")

    def test_i_min_finish_signal_not_functional_evidence(self):
        result=self.assess(RecoveryDecision.FINISH_STAGE)
        self.assertEqual(result.status,DesulfResponseStatus.PHASE_SIGNAL_ONLY)
        self.assertFalse(result.stop_requested)

    def test_unknown_and_good_proxy_do_not_stop_or_extend_phase(self):
        for signal in (RecoveryDecision.CONTINUE,RecoveryDecision.FINISH_STAGE):
            result=self.assess(signal)
            self.assertFalse(result.stop_requested)
            self.assertEqual(result.useful_effect,"UNKNOWN")

    def test_comparable_verified_insufficient_or_worsening_can_stop_method(self):
        for effect in (UsefulEffect.INSUFFICIENT,UsefulEffect.WORSENED):
            with self.subTest(effect=effect):
                conclusion=comparable(effect=effect)
                result=self.assess(conclusion=conclusion)
                self.assertTrue(result.stop_requested)
                self.assertEqual(result.reason,"desulfation_response_unestablished")
                self.assertEqual(result.independent_reference,"reference:comparable:test")
                self.assertEqual(result.useful_effect,effect.value)

    def test_independently_adequate_function_ends_recovery_without_soh_claim(self):
        baseline = comparable(effect=UsefulEffect.UNKNOWN)
        adequate = replace(baseline, functional=FunctionalResult(
            function=FunctionalAssessment.ADEQUATE,
            function_reference="field:verified-start:123"))
        result = self.assess(conclusion=adequate)
        self.assertTrue(result.stop_requested)
        self.assertEqual(result.status, DesulfResponseStatus.FUNCTION_SUFFICIENT)
        self.assertEqual(result.reason, "desulfation_function_sufficient")
        self.assertEqual(result.useful_effect, "UNKNOWN")
        self.assertEqual(result.independent_reference, "field:verified-start:123")
        conflict = replace(adequate, functional=FunctionalResult(
            function=FunctionalAssessment.ADEQUATE,
            function_reference="field:verified-start:123",
            effect=UsefulEffect.WORSENED,
            effect_reference="field:independent-worsening"))
        self.assertEqual(self.assess(conclusion=conflict).status,
                         DesulfResponseStatus.INSUFFICIENT_EFFECT)
        for altered in (replace(adequate, comparable_window=False),
                        replace(adequate, native_fresh=False),
                        replace(adequate, session_id="previous-session")):
            with self.subTest(altered=altered):
                self.assertFalse(self.assess(conclusion=altered).stop_requested)

    def test_unmatched_or_unqualified_review_cannot_halt_stage(self):
        baseline=comparable()
        cases=(replace(baseline,session_id="old"),
               replace(baseline,battery_id="old"),
               replace(baseline,native_fresh=False),
               replace(baseline,comparable_window=None),
               replace(baseline,sample_valid=False),
               replace(baseline,output_on=False),
               replace(baseline,observation=replace(baseline.observation,timestamp_s=10000.)),
               replace(baseline,functional=FunctionalResult()),)
        for index,bad in enumerate(cases):
            with self.subTest(case=index):
                result=self.assess(conclusion=bad)
                self.assertFalse(result.stop_requested)
                self.assertEqual(result.useful_effect,"UNKNOWN")

    def test_invalid_analytic_type_never_claims_useful_effect(self):
        result=assess_desulf_response(
            decision=None,conclusion=None,session_id="x",
            battery_id="x",timestamp_s=11.)
        self.assertFalse(result.stop_requested)
        self.assertEqual(result.status,DesulfResponseStatus.OBSERVE)


class DesulfResponseOwnerIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        # The existing STOP owner may open the shared aiosqlite registry.
        # Close the test-owned connection; a non-daemon SQLite worker must
        # not survive the completed test process.
        import database
        await database.close_db()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.session_patch=patch("charge_controller.SESSION_FILE",
                                 self.temp.name+"/active_session.json")
        self.session_patch.start()
        self.addCleanup(self.session_patch.stop)

    def host(self, *, signal, now=10000.):
        helper=DesulfationOwnershipCutoverTests(
            "test_imin_or_delta_evidence_cannot_finish_intermediate_recovery")
        host=helper._controller(profile="EFB",capacity=70,now=now)
        host._v2_runtime=FixedRuntime(
            analysis_at(now+100,voltage=16.3,current=.5),decision=signal)
        return host

    async def tick(self,host,*,now=10100.):
        with patch("application.charge_session_tick.time.time",return_value=now):
            return await run_charge_session_tick(
                host,voltage=16.3,current=.5,temp_ext=25.,
                is_cv=True,ah=12.,output_is_on=True,is_cc=False)

    async def test_actual_stage_dispatch_physical_off_request_on_bad_signal(self):
        for signal,reason in (
            (RecoveryDecision.HOLD_OUTPUT_OFF,"desulfation_signal_data_invalid"),
            (RecoveryDecision.PAUSE_THERMAL,"desulfation_signal_thermal_stop"),
            (RecoveryDecision.REST_AND_DIAGNOSE,"desulfation_signal_voltage_sag_review"),
        ):
            with self.subTest(signal=signal):
                host=self.host(signal=signal)
                actions=await self.tick(host)
                self.assertEqual(host.current_stage,host.STAGE_DONE)
                self.assertTrue(actions.get("turn_off"))
                self.assertNotIn("turn_on",actions)
                self.assertNotIn("set_voltage",actions)
                self.assertNotIn("set_current",actions)
                self.assertEqual(actions["desulf_response"]["reason"],reason)
                self.assertEqual(actions["recovery_shadow"]["trace_point"]["desulf_response"],
                                 actions["desulf_response"])
                self.assertEqual(
                    actions["recovery_shadow"]["trace_point"]["desulf_next_step"]["next_action"],
                    "STOP_AND_REVIEW")
                self.assertEqual(actions["recovery_shadow"]["authority_decision"]["action"],
                                 "stop_and_diagnose")

    async def test_unknown_effect_remains_bounded_original_stage(self):
        host=self.host(signal=RecoveryDecision.CONTINUE)
        actions=await self.tick(host)
        self.assertEqual(host.current_stage,host.STAGE_DESULFATION)
        self.assertNotIn("turn_off",actions)
        self.assertNotIn("set_voltage",actions)
        self.assertNotIn("turn_on",actions)
        self.assertEqual(actions["desulf_response"]["useful_effect"],"UNKNOWN")

    async def test_end_of_charge_signal_does_not_claim_desulf_success(self):
        host=self.host(signal=RecoveryDecision.FINISH_STAGE)
        actions=await self.tick(host)
        self.assertEqual(host.current_stage,host.STAGE_DESULFATION)
        self.assertNotIn("turn_off",actions)
        self.assertEqual(actions["desulf_response"]["status"],
                         DesulfResponseStatus.PHASE_SIGNAL_ONLY.value)


    async def test_real_stage_stops_method_on_matched_independent_effect(self):
        # The application does not manufacture these claims: a separately
        # qualified result has to be supplied by a future/admitted diagnostic
        # owner. This synthetic trace exercises the actual stage integration.
        for effect in (UsefulEffect.INSUFFICIENT,UsefulEffect.WORSENED):
            with self.subTest(effect=effect):
                host=self.host(signal=RecoveryDecision.CONTINUE)
                host._v2_battery_id="battery"
                proven=comparable(timestamp=10100.,effect=effect)
                with patch(
                     "runtime.charge.evidence.analytical_conclusion.project_analytical_conclusion",
                     return_value=proven):
                    actions=await self.tick(host)
                self.assertEqual(host.current_stage,host.STAGE_DONE)
                self.assertTrue(actions.get("turn_off"))
                self.assertNotIn("turn_on",actions)
                self.assertNotIn("set_voltage",actions)
                self.assertNotIn("set_current",actions)
                self.assertEqual(actions["desulf_response"]["reason"],
                                 "desulfation_response_unestablished")
                self.assertEqual(actions["desulf_response"]["independent_reference"],
                                 "reference:comparable:test")
                self.assertIsNone(host._recovery_safe_wait)

    async def test_sufficient_function_requests_off_without_claiming_profile_complete(self):
        host = self.host(signal=RecoveryDecision.CONTINUE)
        host._v2_battery_id = "battery"
        proven = comparable(timestamp=10100., effect=UsefulEffect.UNKNOWN)
        proven = replace(proven, functional=FunctionalResult(
            function=FunctionalAssessment.ADEQUATE,
            function_reference="field:verified-function"))
        with patch(
            "runtime.charge.evidence.analytical_conclusion.project_analytical_conclusion",
            return_value=proven,
        ):
            actions = await self.tick(host)
        self.assertEqual(host.current_stage, host.STAGE_DONE)
        self.assertTrue(actions.get("turn_off"))
        self.assertNotIn("turn_on", actions)
        self.assertNotIn("set_voltage", actions)
        self.assertNotIn("set_current", actions)
        self.assertIn("FUNCTION_SUFFICIENT", actions["log_event_sub"])
        self.assertNotIn("PROFILE_COMPLETE", actions["log_event_sub"])
        self.assertEqual(actions["desulf_response"]["useful_effect"], "UNKNOWN")
        self.assertIsNone(host._recovery_safe_wait)

    async def test_broken_optional_effect_classifier_never_changes_owner_output(self):
        host=self.host(signal=RecoveryDecision.CONTINUE)
        with patch("runtime.charge.evidence.desulf_response_assessment.assess_desulf_response",
                   side_effect=RuntimeError("synthetic assessment missing")):
            actions=await self.tick(host)
        self.assertEqual(host.current_stage,host.STAGE_DESULFATION)
        self.assertNotIn("turn_off",actions)
        self.assertNotIn("set_voltage",actions)
        self.assertNotIn("set_current",actions)
        self.assertEqual(actions["desulf_response"]["status"],"unknown")
