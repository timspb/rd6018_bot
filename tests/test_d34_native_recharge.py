"""D34.10a: one original START -> capacity -> new original NORMAL charge visit."""
from __future__ import annotations

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch,AsyncMock
from runtime.discharge.cdc_interlock import OutputState,ChargePath
from tests import test_d34_one_start_original_capacity as base


class NativeRecharge(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await base.OriginalCapacitySingleStart.asyncSetUp(self)

    async def asyncTearDown(self):
        await base.OriginalCapacitySingleStart.asyncTearDown(self)

    def review_model(self,*args):
        return base.OriginalCapacitySingleStart.review_model(self,*args)

    def review_isolation(self,*args):
        return base.OriginalCapacitySingleStart.review_isolation(self,*args)

    async def finish_tick(self,*args,**kwargs):
        return await base.OriginalCapacitySingleStart.finish_tick(self,*args,**kwargs)

    async def record_original_rest(self,*args,**kwargs):
        return await base.OriginalCapacitySingleStart.record_original_rest(self,*args,**kwargs)

    async def reached_recharge(self,*,guarded=False):
        host=await base.OriginalCapacitySingleStart.begin_main_only_capacity(
            self,recharge=True,guarded=guarded)
        for t in (195.,200.,205.,210.,215.):
            actions=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",actions.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="final_recharge":
                break
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertEqual(self.paired.path,ChargePath.OPEN)
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,"final_recharge")
        return host

    async def test_original_recharge_is_same_session_after_contact_proof(self):
        host=await self.reached_recharge()
        sid=host._v2_trace_session_id
        outer_epoch=host._v2_trace_started_at
        original_history=host._research_sequence_cursor.research_stage_history
        old_runtime=host._v2_runtime
        self.assertEqual(sum(a[0]=="enable" for a in self.app.execution_port.physical),1)
        first=await self.finish_tick(220.,output=False)
        self.assertIn("CHARGE_PATH_PENDING",first["log_event"])
        self.assertEqual(self.paired.actions[-1],"CLOSE_PATH")
        self.assertEqual(sum(a[0]=="enable" for a in self.app.execution_port.physical),1)
        await self.finish_tick(225.,output=False)
        self.assertEqual(self.paired.path,ChargePath.CLOSED)
        self.assertIs(self.paired.bw,OutputState.OFF)
        self.assertEqual(sum(a[0]=="enable" for a in self.app.execution_port.physical),2)
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(host._v2_trace_started_at,outer_epoch)
        self.assertEqual(host._research_sequence_cursor.research_stage_history,original_history)
        self.assertIsNot(host._v2_runtime,old_runtime)
        self.assertIsNone(host._research_capacity_main_endpoint)
        self.assertIsNone(host._research_capacity_full_charge)
        self.assertIsNone(host._research_native_terminal_off)
        self.assertEqual(host._research_native_stage_binding.stage_id,"final_recharge")
        self.assertEqual(host.total_start_time,self.wall_base+225.)
        # Synthetic model endpoint fed through the SAME original endpoint
        # producer and terminal CAS, not an invented D18 completion result.
        from application.main_endpoint_projection import project_main_endpoint
        from runtime.charge.decisions import AuthorityAction,AuthorityDecision
        from runtime.charge.evidence.first_stage import FirstStageAssessment,FirstStageState
        from application.main_post_off_rest_receipt import persist_normal_terminal_off_observation
        from runtime.charge.runtime.normal_completion import complete_normal_charge
        with patch("runtime.charge.session_document_projection.time.time",return_value=self.wall_base+240.):
            complete_normal_charge(host,actions={},now=self.wall_base+240.,
                voltage=14.7,current=.2,temp=25.,ah=.15,reason="virtual_recharge_endpoint")
        project_main_endpoint(host,native={"eligible":True,"reason":"free_native_cv"},
            first_stage=FirstStageAssessment(FirstStageState.TAIL_READY,.003,.3,.004,True,"virtual"),
            decision=AuthorityDecision(AuthorityAction.COMPLETE_NORMAL,"virtual"),
            is_cv=True,is_cc=False,timestamp_s=self.wall_base+240.)
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:virtual-recharge",
            observed_at_s=self.wall_base+242.,session_file=self.session_file))
        advanced=await self.finish_tick(245.,output=False)
        self.assertIn("final_recharge -> disposition",advanced.get("log_event",""))
        finished=await self.finish_tick(250.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",finished.get("log_event",""))
        events=host._research_sequence_cursor.research_stage_history
        first_charge=events[1]["observed"]["full_charge_preparation"]
        last_charge=events[-2]["observed"]["full_charge_preparation"]
        self.assertEqual(first_charge["charge_session_reference"],last_charge["charge_session_reference"])
        self.assertNotEqual(first_charge["physical_off_reference"],last_charge["physical_off_reference"])
        self.assertGreater(last_charge["completed_at_s"],first_charge["completed_at_s"])
        self.assertEqual(len(self.model_reviews),2)
        self.assertEqual(self.paired.actions.count("CLOSE_PATH"),1)

    async def test_new_guard_epoch_requires_real_d18_full_dual_off(self):
        host=await self.reached_recharge(guarded=True)
        from runtime.charge.persistence import read_canonical_session
        from runtime.charge.strategy.main_guard_session import attach_guard,GuardJournalError
        from dataclasses import replace
        saved=read_canonical_session(self.session_file)
        old=host._main_current_guard
        new=old.next_independent_main(
            segment_id=f"{old.session_id}:MAIN:final_recharge:1",
            allowed_current_a=old.initial_limit_a)
        import copy
        for damage in ("lost_d18","partial","missing_off","foreign_attempt"):
            with self.subTest(damage=damage):
                fake=copy.deepcopy(saved)
                snap=fake["research_composite_session_v1"]
                if damage=="lost_d18":
                    snap["stage_results"].pop()
                elif damage=="partial":
                    snap["stage_results"][-1]["observed"]["discharge"][
                        "finalized_result"]="PARTIAL_PROTOCOL_RESULT"
                elif damage=="missing_off":
                    snap["stage_results"][-1]["observed"]["discharge"][
                        "bw_off_reference"]=None
                else:
                    snap["completed_discharge_sessions"]=[]
                with self.assertRaises(GuardJournalError):
                    attach_guard(fake,new,now_s=self.wall_base+215.,
                                 expected_revision=host._main_current_guard_revision)
        self.assertEqual(host._main_current_guard.hardware_limit_a,3.)
        self.assertEqual(read_canonical_session(self.session_file),saved)

    async def test_unqualified_charge_path_never_enables_recharge(self):
        host=await self.reached_recharge()
        self.paired.prepare_charge_path=AsyncMock(return_value=None)
        result=await self.finish_tick(220.,output=False)
        self.assertIn("CHARGE_PATH_PENDING",result["log_event"])
        self.assertEqual(sum(a[0]=="enable" for a in self.app.execution_port.physical),1)
        self.assertIsNone(host._research_native_stage_binding)


    async def test_loss_of_charge_path_stops_same_original_owner(self):
        host=await self.reached_recharge()
        await self.finish_tick(220.,output=False)
        await self.finish_tick(225.,output=False)
        self.assertEqual(self.app.execution_port.hass.live["switch"],"on")
        self.paired.path=ChargePath.OPEN
        result=await self.finish_tick(230.,output=True,current=.9)
        self.assertIn("original_paired_charge_path_lost",result["log_event"])
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(self.app.execution_port.hass.live["switch"],"off")
        self.assertIs(self.paired.bw,OutputState.OFF)


    async def test_independent_main_segment_restores_method_cap_after_qualified_load(self):
        host=await self.reached_recharge(guarded=True)
        from runtime.charge.persistence import read_canonical_session
        from runtime.charge.strategy.main_guard_session import read_guard
        prior=read_canonical_session(self.session_file)
        self.assertEqual(prior["main_current_guard_v1"]["snapshot"]["hardware_limit_a"],3.)
        self.assertFalse(prior["main_current_guard_v1"]["snapshot"]["last_output_on"])
        original_enable=self.app.execution_port.enable
        self.app.execution_port.enable=AsyncMock(side_effect=original_enable)
        await self.finish_tick(220.,output=False)
        result=await self.finish_tick(225.,output=False)
        self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
        self.app.execution_port.enable.assert_awaited_once()
        intent=self.app.execution_port.enable.await_args.args[0]
        self.assertEqual(intent.requested_current_a,7.)
        new=read_canonical_session(self.session_file)
        restored,revision=read_guard(new,session_id=host._v2_trace_session_id,
            battery_id=host._v2_battery_id,now_s=self.wall_base+225.)
        self.assertEqual(restored.hardware_limit_a,7.)
        self.assertEqual(restored.initial_limit_a,7.)
        self.assertEqual(restored.proposal_sequence,1)
        self.assertNotEqual(
            prior["main_current_guard_v1"]["snapshot"]["segment_id"],
            restored.segment_id)
        self.assertEqual(revision,host._main_current_guard_revision)
