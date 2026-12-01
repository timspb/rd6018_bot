"""One complete functional virtual service route without parallel actuators.

Existing RD execution lock/VirtualESP + simulated BW/XH -> actual D18
discharge reducer -> canonical D18 sequence -> existing SQLite capacity pair
writer -> installed Telegram selected-battery Qout/next decision route.

All BW/XH physical witnesses and load measurements are SYNTHETIC. This tests
software composition only, and never qualifies A1-A7 or automatic START.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import database
from battery_registry import init_battery_registry, upsert_battery, get_battery
from pb_domain import BatteryIdentity, BatteryChemistry
from runtime.discharge.cdc_interlock import Request, OutputState
from runtime.discharge.bw600_candidate_reader import CandidateTransport
from tests.test_d19_bw600_paired_virtual_execution import FakePairedRig
from tests.test_d18_discharge_offline import begin, sample, program
from runtime.discharge.offline_monitor import observe_discharge
from runtime.discharge.capacity_start import bind_prepared_capacity_start
from runtime.discharge.stop_policy import Reason, Result
from runtime.discharge.sequence import (
    SequenceCursor, SequenceStatus, complete_reviewed_step,
)
from runtime.discharge.charge_preparation import ReviewedFullChargePreparation
from runtime.discharge.postcharge_rest import ReviewedPostChargeRest
from runtime.discharge.service_composition import ServiceModules, compose_service_plan
from tests.test_d18_capacity_functional_evidence import review
from application.service_discharge_capacity_pair import (
    CapacityPairReview, record_reviewed_capacity_pair,
)
from runtime.charge.evidence.post_service_recommendation import recommend_after_service
from runtime.charge.evidence.functional_comparison import assess_functional_comparison
from runtime.ui.telegram import battery_selection
from runtime import production_runtime
from test_recipe_real_callback_chain import _Message


class CompleteVirtualBatteryServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.temp=tempfile.TemporaryDirectory()
        self.old_db=database.DB_PATH
        database.DB_PATH=str(Path(self.temp.name)/"service.sqlite")
        await init_battery_registry()
        self.identity=BatteryIdentity(
            "synthetic:70Ah",BatteryChemistry.EFB,70.,
            "Synthetic Maker","Model")
        await upsert_battery(self.identity,updated_at=100.)
        self.rig=FakePairedRig(CandidateTransport.USB)
        self.user_id=735521
        self.prior=battery_selection._selected_battery.get(self.user_id)
        self.program=program()
        self.sequence=compose_service_plan(ServiceModules(
            battery_id=self.identity.battery_id,
            review_reference="synthetic:reviewed-service-sequence",
            diagnosis_reference="initial-independent-diagnosis",
            baseline_capacity=self.program,
            treatment_reference="diagnostic-treatment-selection",
            post_capacity=self.program,
            final_charge_reference="final-charge-if-serviceable",
        ))
        self.cursor=SequenceCursor(self.sequence)
        self.handlers={
            h.callback.__name__:h.callback for h in
            production_runtime.router.observers["message"].handlers
        }

    async def asyncTearDown(self):
        if self.prior is None:
            battery_selection._selected_battery.pop(self.user_id,None)
        else:
            battery_selection._selected_battery[self.user_id]=self.prior
        await database.close_db()
        database.DB_PATH=self.old_db
        self.temp.cleanup()

    async def charge_and_verify_off(self):
        # A reviewed charging decision precedes a *capacity* experiment.
        # Physical switching here is from the existing fake one-owner rig,
        # never a substitute for certified installed firmware.
        if self.rig.revision == 0:
            self.assertTrue(await self.rig.fake_mode_change())
        self.assertIs(await self.rig.step("CHARGE"),Request.CLOSE_PATH)
        self.rig.observe_path()
        self.assertIs(await self.rig.step("CHARGE"),Request.RD_ON)
        self.assertEqual(self.rig.esp.rd.fc03(18)[0],1)
        self.assertIs(self.rig.bw,OutputState.OFF)
        self.assertIs(await self.rig.step("DISCHARGE"),Request.RD_OFF)
        self.assertEqual(self.rig.esp.rd.fc03(18)[0],0)
        self.assertIs(self.rig.bw,OutputState.OFF)

    def synthetic_full_charge(self, suffix):
        # Externally fabricated synthetic metrology/method witness. NEVER
        # extrapolate this fixture into a real D08 manufacturer profile.
        return ReviewedFullChargePreparation(
            battery_id=self.identity.battery_id,
            model_profile_reference="synthetic:model-profile",
            charge_session_reference="synthetic:charge-session:"+suffix,
            physical_off_reference="execution-port-off:synthetic:"+suffix,
            independent_review_reference="synthetic:scientific-review:"+suffix,
            completed_at_s=1000. if suffix=="baseline" else 2500.,
            model_profile_applicability_reviewed=True,
            model_charge_endpoint_reviewed=True,
            physical_off_independently_reviewed=True)

    def synthetic_rest(self, charge):
        return ReviewedPostChargeRest(
            battery_id=self.identity.battery_id,
            charge_session_reference=charge.charge_session_reference,
            rest_observation_reference=charge.charge_session_reference+":rest",
            independent_review_reference=charge.independent_review_reference+":rest",
            started_at_s=charge.completed_at_s,
            completed_at_s=charge.completed_at_s+60.,
            model_rest_method_reference="synthetic:model-rest-protocol",
            rest_method_qualified=True,
            comparable_starting_conditions_reviewed=True,
            physical_output_off_throughout_reviewed=True)

    async def prepare_baseline(self):
        self.advance(diagnostics_accepted=True,
            diagnostic_decision_reference="SYNTHETIC:diagnostic-evaluation-a")
        await self.charge_and_verify_off()
        self.advance(charge_method_completed=True,
                     full_charge_preparation=self.synthetic_full_charge(
                         "baseline" if self.cursor.position==1 else "after"))
        self.advance(rest_comparable=True,
                     postcharge_rest_review=self.synthetic_rest(
                         self.cursor.pending_capacity_charge))
        self.assertEqual(self.cursor.position,3)

    async def enter_discharge(self):
        # Before any possible physical LOAD ON, bind the reviewed charging
        # and REST evidence to this exact synthetic discharge session.
        rest=self.cursor.pending_capacity_rest
        session=("synthetic:after" if self.cursor.completed_discharge_sessions
                 else "synthetic:before")
        self.prepared_discharge_attempt=bind_prepared_capacity_start(
            self.cursor,replace(begin(self.program),session_id=session),
            started_at_s=rest.completed_at_s+10.,
            last_state_change_at_s=rest.started_at_s)
        # Real existing serialized RD owner, synthetic XH path/FX controls.
        if self.rig.path.value=="OPEN" and self.rig.revision==0:
            self.assertTrue(await self.rig.fake_mode_change())
        if self.rig.esp.rd.fc03(18)[0] == 1:
            self.assertIs(await self.rig.step("DISCHARGE"),Request.RD_OFF)
        self.assertIs(await self.rig.step("DISCHARGE"),Request.OPEN_PATH)
        self.assertIs(await self.rig.step("DISCHARGE"),Request.HOLD)
        self.rig.observe_path()
        self.assertIs(await self.rig.step("DISCHARGE"),Request.BW_ON)
        self.assertIs(self.rig.bw,OutputState.ON)
        self.assertEqual(self.rig.esp.rd.fc03(18)[0],0)
        self.rig.assert_exclusive()

    async def complete_discharge(self,session_id,current_a,*,post_treatment=False):
        self.assertIs(self.rig.bw,OutputState.ON)
        # Exact D18 policy: external metrology samples at actual (synthetic)
        # load start, continuous 10 s intervals, canonical voltage endpoint.
        attempt=self.prepared_discharge_attempt
        self.assertEqual(attempt.session_id,session_id)
        tick=None
        samples=((0.,12.6),(10.,12.0),(20.,11.6),(30.,10.8)) if post_treatment else (
            (0.,12.6),(10.,12.0),(20.,10.8))
        for t,voltage in samples:
            self.assertIs(self.rig.bw,OutputState.ON)
            self.assertEqual(self.rig.esp.rd.fc03(18)[0],0)
            tick=observe_discharge(attempt,sample(t,voltage,current_a))
            attempt=tick.attempt
        self.assertIsNotNone(tick)
        self.assertEqual(tick.decision.reason,Reason.ENDPOINT)
        self.assertEqual(tick.decision.result,Result.CANDIDATE)
        # D18's stop proposal never authorizes retaining the physical load.
        self.assertTrue(tick.decision.request_off)
        self.assertIs(await self.rig.step("CHARGE"),Request.BW_OFF)
        self.assertIs(self.rig.bw,OutputState.OFF)
        self.rig.assert_exclusive()
        self.assertEqual(self.rig.esp.rd.fc03(18)[0],0)
        # In this bench, dual OFF and post-stop exposure are synthetic
        # model observations, NOT real independent FX/XH certification.
        charge=self.cursor.pending_capacity_charge
        rest=self.cursor.pending_capacity_rest
        reviewed=review(
            tick,completed_at_s=3000. if post_treatment else 1120.,
            observation_reference=(
                "SYNTHETIC:after-independent-load-off" if post_treatment
                else "SYNTHETIC:before-independent-load-off"),
            charge_preparation_reference=charge.charge_session_reference,
            preparation_rest_reference=rest.rest_observation_reference,
            preparation_completed_at_s=rest.completed_at_s)
        return tick,reviewed

    def advance(self,**kwargs):
        reference=self.sequence.steps[self.cursor.position].reference
        result=complete_reviewed_step(
            self.cursor,step_reference=reference,
            independent_rd_off=True,independent_bw_off=True,
            physical_load_off=True,exposure_bounded_until_off=True,
            independent_review_accepted=True,**kwargs)
        self.assertNotIn(result.status,(
            SequenceStatus.AWAIT_PHYSICAL_OFF,
            SequenceStatus.STOP_AND_REVIEW))
        self.cursor=result.cursor
        self.assertFalse(result.may_actuate)
        return result

    async def telegram(self):
        battery_selection._selected_battery[self.user_id]=await get_battery(
            self.identity.battery_id)
        message=_Message()
        message.text="/battery_capacity"
        message.from_user=SimpleNamespace(id=self.user_id)
        with patch.object(production_runtime,"_check_chat_and_respond",
                          return_value=True):
            await self.handlers["battery_capacity_handler"](message)
        return message.sent[0][0]

    async def test_preload_preparation_freshness_and_intervening_events(self):
        await self.prepare_baseline()
        rest=self.cursor.pending_capacity_rest
        self.assertIs(self.rig.bw,OutputState.OFF)
        attempt=replace(begin(self.program),session_id="synthetic:before")
        for changed in (
            dict(started_at_s=rest.completed_at_s),
            dict(started_at_s=rest.completed_at_s+301.),
            dict(last_state_change_at_s=rest.started_at_s+1.),
            dict(last_state_change_at_s=float("nan")),
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                bind_prepared_capacity_start(self.cursor,attempt,**(
                    dict(started_at_s=rest.completed_at_s+10.,
                         last_state_change_at_s=rest.started_at_s)|changed))
            self.assertIs(self.rig.bw,OutputState.OFF)
        with self.assertRaises(ValueError):
            bind_prepared_capacity_start(
                self.cursor,replace(attempt,program=replace(
                    self.program,max_preparation_age_s=None)),
                started_at_s=rest.completed_at_s+10.,
                last_state_change_at_s=rest.started_at_s)
        self.assertIs(self.rig.bw,OutputState.OFF)
        await self.enter_discharge()
        bound=self.prepared_discharge_attempt
        self.assertEqual(bound.preparation_charge_session_reference,
                         self.cursor.pending_capacity_charge.charge_session_reference)
        self.assertEqual(bound.preparation_rest_observation_reference,
                         self.cursor.pending_capacity_rest.rest_observation_reference)
        self.assertIs(self.rig.bw,OutputState.ON)

    async def test_real_virtual_owner_through_dual_off_qout_to_human_decision(self):
        # Diagnosis -> appropriate full charge -> independently reviewed REST
        # MUST precede even optional baseline capacity. Never infer SOC from
        # raw first Qout after an unknown initial state.
        await self.prepare_baseline()
        await self.enter_discharge()
        before,first=await self.complete_discharge("synthetic:before",3.0)
        step=self.advance(discharge_decision=before.decision,
                          discharge_tick=before,discharge_result=Result.FULL)
        self.assertEqual(step.next_reference,"diagnostic-treatment-selection")
        # A restorative method is an independent diagnosis-driven decision,
        # not an automatic consequence of completing baseline discharge.
        self.advance(treatment_reviewed=True,
            treatment_diagnosis_reference="SYNTHETIC:diagnostic-evaluation-a")
        self.advance(treatment_completed=True,
            treatment_completion_reference="SYNTHETIC:independent-completed-treatment")
        await self.charge_and_verify_off()
        self.advance(charge_method_completed=True,
                     full_charge_preparation=self.synthetic_full_charge(
                         "baseline" if self.cursor.position==1 else "after"))
        self.advance(rest_comparable=True,
                     postcharge_rest_review=self.synthetic_rest(
                         self.cursor.pending_capacity_charge))
        # Paired CC must use SAME current/method, not 2.5A vs 3A.
        await self.enter_discharge()
        after,last=await self.complete_discharge(
            "synthetic:after",3.0,post_treatment=True)
        next_step=self.advance(discharge_decision=after.decision,
                               discharge_tick=after,discharge_result=Result.FULL)
        self.assertEqual(next_step.next_reference,"final-charge-if-serviceable")
        await self.charge_and_verify_off()
        final=self.advance(charge_method_completed=True)
        self.assertIs(final.status,SequenceStatus.FINISHED)
        self.assertEqual(self.cursor.position,10)
        self.assertIs(self.rig.bw,OutputState.OFF)
        self.assertEqual(self.rig.esp.rd.fc03(18)[0],0)
        self.rig.assert_exclusive()
        receipt=await record_reviewed_capacity_pair(
            before=before,before_review=first,
            after=after,after_review=last,
            comparison=CapacityPairReview(
                treatment_completed_at_s=2000.,
                treatment_reference="SYNTHETIC:diagnostically-selected-treatment",
                review_reference="SYNTHETIC:independent-method-approval",
                minimum_meaningful_gain_ah=.001,
                required_usable_capacity_ah=None,
                max_temperature_difference_c=2.),
            reviewed_at_s=3200.)
        self.assertTrue(receipt.compared)
        self.assertEqual(receipt.effect,"SUPPORTED")
        from battery_registry import latest_service_review
        stored=await latest_service_review(self.identity.battery_id)
        assessment=assess_functional_comparison(
            stored.evidence.functional_comparison)
        next_action=recommend_after_service(assessment)
        self.assertFalse(next_action.metadata()["may_start_charge"])
        visible=await self.telegram()
        self.assertIn("Measured available capacity (Qout)",visible)
        self.assertIn("Before:",visible)
        self.assertIn("After:",visible)
        self.assertIn("SUPPORTED",visible)
        self.assertIn("Next service decision",visible)
        self.assertIn("not C20/SOH/CCA",visible)
        from runtime.ui.telegram.post_service_guidance import format_post_service_guidance
        self.assertIn(format_post_service_guidance(
            next_action.next_action.value),visible)
        self.assertIn("not safety clearance",visible)
        self.assertEqual(self.rig.esp.rd.writes,
                         [(18,1),(18,0)]*3)
        self.assertFalse(final.may_actuate)

    async def test_source_epoch_change_invalidates_xh_witness_before_load_on(self):
        await self.prepare_baseline()
        await self.enter_discharge()
        self.assertIs(await self.rig.step("CHARGE"),Request.BW_OFF)
        self.assertIs(self.rig.bw,OutputState.OFF)
        self.assertIs(await self.rig.step("CHARGE"),Request.CLOSE_PATH)
        self.rig.observe_path()
        self.rig.esp.disconnect()
        self.rig.esp.connect()
        # The old XH proof is from a previous ESP producer epoch.
        decision=await self.rig.step("CHARGE")
        self.assertIn(decision,(Request.STOP_ALL,Request.HOLD))
        self.assertEqual(self.rig.esp.rd.fc03(18)[0],0)
        self.assertEqual(self.rig.bw,OutputState.OFF)
        self.assertIn("No current reviewed capacity pair",await self.telegram())

    async def test_unqualified_rest_review_prohibits_new_discharge_and_qout(self):
        await self.prepare_baseline()
        await self.enter_discharge()
        before,_=await self.complete_discharge("synthetic:before",3.0)
        self.advance(discharge_decision=before.decision,
                     discharge_tick=before,discharge_result=Result.FULL)
        # Even with a separately accepted ordinary charge, apparent OFF is
        # not independent comparable relaxation data.
        self.advance(treatment_reviewed=True,
            treatment_diagnosis_reference="SYNTHETIC:diagnostic-evaluation-a")
        self.advance(treatment_completed=True,
            treatment_completion_reference="SYNTHETIC:independent-completed-treatment")
        self.advance(charge_method_completed=True,
                     full_charge_preparation=self.synthetic_full_charge("after"))
        incomplete=complete_reviewed_step(
            self.cursor,step_reference="post-treatment-rest",
            independent_rd_off=True,independent_bw_off=True,
            physical_load_off=True,exposure_bounded_until_off=True,
            independent_review_accepted=True,rest_comparable=False)
        self.assertIs(incomplete.status,SequenceStatus.STOP_AND_REVIEW)
        self.assertTrue(incomplete.cursor.halted)
        self.assertIsNone(incomplete.next_reference)
        self.assertFalse(incomplete.may_actuate)
        self.assertEqual(self.rig.esp.rd.fc03(18)[0],0)
        self.assertIs(self.rig.bw,OutputState.OFF)
        self.assertIn("No current reviewed capacity pair",await self.telegram())

    async def test_failed_bw_off_prevents_advancing_and_no_capacity_is_recorded(self):
        await self.prepare_baseline()
        await self.enter_discharge()
        attempt=replace(begin(self.program),session_id="synthetic:failed-off")
        tick=None
        for t,v in ((0.,12.6),(10.,12.0),(20.,10.8)):
            tick=observe_discharge(attempt,sample(t,v,3.))
            attempt=tick.attempt
        self.rig.failed_bw_off=True
        self.assertIs(await self.rig.step("CHARGE"),Request.BW_OFF)
        self.assertIs(self.rig.bw,OutputState.UNKNOWN)
        rejected=complete_reviewed_step(
            self.cursor,step_reference="baseline-capacity",
            independent_rd_off=True,independent_bw_off=False,
            physical_load_off=None,exposure_bounded_until_off=None,
            independent_review_accepted=True,
            discharge_decision=tick.decision,discharge_result=Result.FULL)
        self.assertEqual(rejected.status,SequenceStatus.AWAIT_PHYSICAL_OFF)
        self.assertTrue(rejected.cursor.halted)
        self.assertFalse(rejected.may_actuate)
        self.assertIs(await self.rig.step("CHARGE"),Request.BW_OFF)
        self.assertEqual(self.rig.esp.rd.fc03(18)[0],0)
        self.assertIn("No current reviewed capacity pair",await self.telegram())


if __name__=="__main__":
    unittest.main()
