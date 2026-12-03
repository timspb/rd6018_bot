"""D34.10b virtual repeated controlled CAPACITY using the original D18 owner.

This measures repeatability, not efficacy of a treatment: no restoration step
is inserted in this synthetic exercise. No real equipment or metrology data.
"""
from __future__ import annotations

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from pathlib import Path
import aiosqlite
import database

from tests import test_d34_one_start_original_capacity as base
from tests.test_d34_native_recharge import NativeRecharge
from runtime.discharge.cdc_interlock import OutputState,ChargePath
from runtime.charge.observability.voltage_relaxation import VoltageRelaxationRecorder
from tests.test_voltage_relaxation import context,sample as rest_sample


class ComparedCapacityCycles(NativeRecharge):
    def comparison_review(self,battery_id,first_id,second_id,profile,
                          first_charge,first_rest,second_charge,second_rest,
                          first_measurement,second_measurement):
        from application.research_capacity_comparison import IndependentCapacityPairReview
        self.comparison_reviews.append((first_id,second_id))
        return IndependentCapacityPairReview(
            battery_id,first_id,second_id,profile.method_reference,
            "virtual:independent-temperature-comparability",
            temperature_comparable=True,preparation_comparable=True)

    async def perform_full_cycle(self):
        self.comparison_reviews=[]
        host=await base.OriginalCapacitySingleStart.begin_main_only_capacity(
            self,comparative=True)
        for t in (195.,200.,205.,210.,215.):
            outcome=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="post_measurement_main":
                break
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertIs(self.paired.path,ChargePath.OPEN)
        # No manual START; only the original paired charge-path owner closes
        # XH then a new original Native stage enables RD.
        first=await self.finish_tick(220.,output=False)
        self.assertIn("CHARGE_PATH_PENDING",first["log_event"])
        await self.finish_tick(225.,output=False)
        self.assertIs(self.paired.path,ChargePath.CLOSED)
        self.assertEqual(host._research_native_stage_binding.stage_id,"post_measurement_main")
        from runtime.charge.runtime.normal_completion import complete_normal_charge
        from application.main_endpoint_projection import project_main_endpoint
        from runtime.charge.decisions import AuthorityAction,AuthorityDecision
        from runtime.charge.evidence.first_stage import FirstStageAssessment,FirstStageState
        from application.main_post_off_rest_receipt import persist_normal_terminal_off_observation
        with patch("runtime.charge.session_document_projection.time.time",
                   return_value=self.wall_base+240.):
            complete_normal_charge(host,actions={},now=self.wall_base+240.,
                voltage=14.7,current=.2,temp=25.,ah=.15,
                reason="virtual_second_full_charge")
        project_main_endpoint(host,native={"eligible":True,"reason":"free_native_cv"},
            first_stage=FirstStageAssessment(FirstStageState.TAIL_READY,.003,.3,.004,True,"virtual"),
            decision=AuthorityDecision(AuthorityAction.COMPLETE_NORMAL,"virtual"),
            is_cv=True,is_cc=False,timestamp_s=self.wall_base+240.)
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:second-full-charge",
            observed_at_s=self.wall_base+242.,session_file=self.session_file))
        advanced=await self.finish_tick(245.,output=False)
        self.assertIn("post_measurement_main -> post_rest",advanced.get("log_event",""))
        charge=host._research_sequence_cursor.pending_capacity_charge
        self.assertEqual(charge.physical_off_reference,
                         "execution-port-off:second-full-charge")
        self.assertEqual(len(self.model_reviews),2)
        # Real unchanged D063 SQLite recorder for the second rest.
        path=Path(database.DB_PATH).with_name("voltage_relaxation.db")
        async with aiosqlite.connect(path) as db:
            recorder=VoltageRelaxationRecorder()
            for stamp in (250.,280.,310.):
                await self.finish_tick(stamp,output=False)
                record=context(live=rest_sample(v=13.1,temp=22.),
                    stage="Done",now=self.wall_base+stamp,
                    epoch=charge.completed_at_s,
                    session=charge.charge_session_reference,next_stage="DONE")
                record["safe_wait_stage"]="Done"
                record["battery_id"]="efb-70"
                await recorder.observe(db,**record)
        second_rest=await self.finish_tick(315.,output=False)
        self.assertIn("post_rest -> post_load",second_rest.get("log_event",""))
        self.assertEqual(len(self.isolation_reviews),2)
        for stamp in (320.,325.,330.,335.,340.):
            result=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="final_recharge":
                break
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        self.assertIs(self.paired.path,ChargePath.OPEN)
        self.assertEqual(host._research_sequence_cursor.plan.steps[
                host._research_sequence_cursor.position].reference,"final_recharge")
        return host

    async def test_two_full_qualified_capacity_visits_under_one_start(self):
        host=await self.perform_full_cycle()
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","native_main","rest","load","post_measurement_main",
            "post_rest","post_load"])
        first=history[3]["observed"]["discharge"]
        second=history[6]["observed"]["discharge"]
        self.assertEqual(first["finalized_result"],"FULL_PROTOCOL_RESULT")
        self.assertEqual(second["finalized_result"],"FULL_PROTOCOL_RESULT")
        self.assertGreater(first["observed_ah"],0)
        self.assertGreater(second["observed_ah"],0)
        self.assertNotEqual(first["session_id"],second["session_id"])
        compared=history[6]["observed"]["capacity_comparison"]
        self.assertEqual(compared["status"],"COMPARABLE_REVIEWED")
        self.assertEqual(compared["first_discharge_session"],first["session_id"])
        self.assertEqual(compared["second_discharge_session"],second["session_id"])
        self.assertAlmostEqual(compared["difference_ah"],
                               second["observed_ah"]-first["observed_ah"])
        self.assertFalse(compared["automatically_proves_recovery"])
        self.assertEqual(len(self.comparison_reviews),1)
        self.assertNotEqual(
            history[1]["observed"]["full_charge_preparation"]["physical_off_reference"],
            history[4]["observed"]["full_charge_preparation"]["physical_off_reference"])
        self.assertNotEqual(
            history[2]["observed"]["postcharge_rest_review"]["rest_observation_reference"],
            history[5]["observed"]["postcharge_rest_review"]["rest_observation_reference"])
        sid=host._v2_trace_session_id
        for stamp in (345.,350.):
            result=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(host._research_native_stage_binding.stage_id,"final_recharge")
        self.assertEqual(sum(a[0]=="enable" for a in self.app.execution_port.physical),3)
        self.assertEqual(self.paired.actions.count("CLOSE_PATH"),2)


    async def test_unreviewed_temperature_never_becomes_capacity_improvement(self):
        self.comparison_review=lambda *args: None
        host=await self.perform_full_cycle()
        compared=host._research_sequence_cursor.research_stage_history[-1][
            "observed"]["capacity_comparison"]
        self.assertEqual(compared["status"],"COMPARABILITY_NOT_ESTABLISHED")
        self.assertIsNone(compared["scientific_review_reference"])
        self.assertNotIn("relative_change_percent",compared)
        self.assertNotIn("difference_ah",compared)
        self.assertFalse(compared["automatically_proves_recovery"])
