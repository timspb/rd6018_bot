from __future__ import annotations

from copy import deepcopy
from unittest import IsolatedAsyncioTestCase

from tests.test_d34_postload_step_composition import (
    PostloadStepComposition,with_bounded_step,
)
from runtime.charge.programs.research_postload_step import (
    postload_step_ids,original_capacity_step_boundary,
)
from runtime.charge.programs.research_main_epoch import (
    independent_main_epoch_evidence,
)
from runtime.charge.programs.research_step_retirement import (
    original_model_finish_step_retired,
)
from runtime.charge.strategy.main_current_guard import MainCurrentGuard
from runtime.charge.persistence import read_canonical_session


def reviewed_passive_recharge(version=5):
    program=with_bounded_step(version)
    stages=program["stages"]
    index=next(i for i,s in enumerate(stages)
               if s["id"]=="post_measurement_main")
    stages.insert(index,{
        "id":"post_step_rest",
        "operation":"rest",
        "working_s":2.,
        "limits":{"max_s":35.},
    })
    stages.insert(index+1,{
        "id":"post_step_analysis",
        "operation":"analysis",
        "working_s":1.,
        "limits":{"max_s":30.},
        "transitions":[
            {"to":"post_measurement_main",
             "when":{"stage":"bounded_step","status":"COMPLETED"}},
            {"to":"disposition"},
        ],
    })
    program["limits"]["max_total_s"]=40000.
    return program


class PostCapacityPassiveDecision(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await PostloadStepComposition.asyncSetUp(self)
        self.research.save(reviewed_passive_recharge(5))
        self.pending.research_program_version=5

    async def asyncTearDown(self):
        await PostloadStepComposition.asyncTearDown(self)

    def review_model(self,*args,**kwargs):
        return PostloadStepComposition.review_model(self,*args,**kwargs)

    def review_isolation(self,*args,**kwargs):
        return PostloadStepComposition.review_isolation(self,*args,**kwargs)

    async def finish_tick(self,*args,**kwargs):
        return await PostloadStepComposition.finish_tick(self,*args,**kwargs)

    async def record_original_rest(self,*args,**kwargs):
        return await PostloadStepComposition.record_original_rest(self,*args,**kwargs)

    async def prepare_original_capacity(self,*args,**kwargs):
        return await PostloadStepComposition.prepare_original_capacity(self,*args,**kwargs)

    async def start_real_step(self,*args,**kwargs):
        return await PostloadStepComposition.start_real_step(self,*args,**kwargs)

    async def through_passive_and_original_native(self):
        host=await self.start_real_step()
        for stamp in (545.,550.,555.,560.,565.,570.):
            output=self.app.execution_port.hass.live["switch"]=="on"
            reply=await self.finish_tick(
                stamp,output=output,current=.5 if output else 0.)
            self.assertNotIn("RESEARCH_STOP",reply.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="post_step_rest":
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,"post_step_rest")
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertEqual(self.app.execution_port.hass.live["switch"],"off")
        for t in (575.,580.,585.,590.,595.):
            outcome=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="post_measurement_main":
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,
            "post_measurement_main")
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history[-3:]],[
            "bounded_step","post_step_rest","post_step_analysis"])
        self.assertEqual(history[-1]["next_stage"],"post_measurement_main")
        self.assertEqual(history[-1]["condition_evaluations"][0]["status"],"MATCH")
        for event in history[-2:]:
            observation=event["observed"]["last_qualified_measurement"]
            self.assertEqual(observation["quality"],"qualified")
            self.assertEqual(observation["source"],"native_rd")
            self.assertEqual(observation["values"]["output_on"],0.)
        published=self.research.load("nir_model_capacity",5)
        self.assertEqual(postload_step_ids(
            published,"post_measurement_main"),(
            "bounded_step","post_step_rest","post_step_analysis"))
        self.assertIsNotNone(original_capacity_step_boundary(
            published,history,
            host._research_sequence_cursor.completed_discharge_sessions,
            "post_measurement_main"))
        durable=read_canonical_session(self.session_file)
        sid=host._v2_trace_session_id
        old=MainCurrentGuard.start(
            session_id=sid,battery_id="efb-70",
            segment_id=sid+":MAIN:first",
            capacity_ah=70.,recipe_initial_current_a=7.)
        replacement=old.next_independent_main(
            segment_id=sid+":MAIN:post_measurement_main:1",
            allowed_current_a=7.)
        self.assertTrue(independent_main_epoch_evidence(
            durable,old,replacement))
        self.assertTrue(original_model_finish_step_retired(durable,durable))
        for t in (600.,605.,610.):
            moved=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",moved.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None)=="post_measurement_main":
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_measurement_main")
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertIsNone(host._step_recipe_session_identity)
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        return host

    async def test_real_post_capacity_step_rest_analytic_native_same_start(self):
        host=await self.through_passive_and_original_native()
        self.assertFalse(host._research_sequence_cursor.halted)
        self.assertEqual([x["stage"] for x in
                          host._research_sequence_cursor.research_stage_history][-3:],[
            "bounded_step","post_step_rest","post_step_analysis"])

    async def test_original_d18_bounded_repeated_rest_does_not_repeat_step_or_start(self):
        doc=reviewed_passive_recharge(6)
        rest=next(x for x in doc["stages"]
                  if x["id"]=="post_step_rest")
        rest["max_visits"]=2
        rest["transitions"]=[
            {"to":"post_step_rest",
             "when":{"stage":"post_step_rest","status":"COMPLETED"}},
            {"to":"post_step_analysis"}]
        rest["on_repeat_exhausted"]="post_step_analysis"
        self.research.save(doc)
        self.pending.research_program_version=6
        host=await self.start_real_step()
        for stamp in (545.,550.,555.,560.,565.,570.,
                      575.,580.,585.,590.,595.,600.,605.):
            output=self.app.execution_port.hass.live["switch"]=="on"
            reply=await self.finish_tick(
                stamp,output=output,current=.5 if output else 0.)
            self.assertNotIn("RESEARCH_STOP",reply.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="post_measurement_main":
                break
        history=host._research_sequence_cursor.research_stage_history
        rest_events=[x for x in history if x["stage"]=="post_step_rest"]
        self.assertEqual(len(rest_events),2)
        self.assertEqual([x["visit"] for x in rest_events],[1,2])
        self.assertEqual([x["outcome"] for x in rest_events],
                         ["COMPLETED","COMPLETED"])
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        step_events=[x for x in history if x["stage"]=="bounded_step"]
        self.assertEqual(len(step_events),1)
        self.assertIsNotNone(original_capacity_step_boundary(
            self.research.load("nir_model_capacity",6),
            history,host._research_sequence_cursor.completed_discharge_sessions,
            "post_measurement_main"))
        for stamp in (610.,615.,620.):
            response=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",response.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None)=="post_measurement_main":
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_measurement_main")

    async def test_actual_manual_sg_requires_same_visit_native_off_before_recharge(self):
        from battery_diagnostics import SpecificGravityMeasurement
        from battery_diagnostics_store import (
            init_battery_diagnostics_store,record_specific_gravity)
        await init_battery_diagnostics_store()
        doc=reviewed_passive_recharge(6)
        position=next(i for i,s in enumerate(doc["stages"])
                      if s["id"]=="post_step_analysis")
        doc["stages"].insert(position,{
            "id":"manual_cell_2","operation":"manual",
            "observation_field":"sg_cell_2",
            "limits":{"max_s":45.},
        })
        self.research.save(doc)
        self.pending.research_program_version=6
        host=await self.start_real_step()
        for stamp in (545.,550.,555.,560.,565.,570.,575.,580.,585.):
            output=self.app.execution_port.hass.live["switch"]=="on"
            reply=await self.finish_tick(
                stamp,output=output,current=.5 if output else 0.)
            self.assertNotIn("RESEARCH_STOP",reply.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="manual_cell_2":
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,
            "manual_cell_2")
        waiting=await self.finish_tick(590.,output=False)
        self.assertEqual(waiting["log_event"],"RESEARCH_MANUAL_MEASUREMENT_PENDING")
        await record_specific_gravity(
            SpecificGravityMeasurement.from_iterable(
                battery_id="efb-70",measured_at=self.wall_base+591.,
                temperature_c=24.2,
                cells=(1.24,1.255,1.25,1.26,1.25,1.255),
                source="manual",context="virtual after bounded Step"))
        advanced=await self.finish_tick(595.,output=False)
        self.assertNotIn("RESEARCH_STOP",advanced.get("log_event",""))
        self.assertIn("manual_cell_2 -> post_step_analysis",
                      advanced.get("log_event",""))
        for t in (600.,605.,610.):
            moved=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",moved.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="post_measurement_main":
                break
        self.assertIn("post_step_analysis -> post_measurement_main",
                      moved.get("log_event",""))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual(history[-2]["stage"],"manual_cell_2")
        observed=history[-2]["observed"]
        self.assertEqual(
            observed["last_qualified_measurement"]["values"]["sg_cell_2"],
            1.255)
        self.assertEqual(
            observed["native_off_confirmation"]["values"]["output_on"],0.)
        published=self.research.load("nir_model_capacity",6)
        self.assertEqual(postload_step_ids(
            published,"post_measurement_main"),(
            "bounded_step","post_step_rest","manual_cell_2",
            "post_step_analysis"))
        self.assertIsNotNone(original_capacity_step_boundary(
            published,history,
            host._research_sequence_cursor.completed_discharge_sessions,
            "post_measurement_main",session_id=host._v2_trace_session_id))
        for mode in ("foreign_battery","missing_off","foreign_session",
                     "native_on","fake_sg"):
            modified=deepcopy(history)
            manual=modified[-2]["observed"]
            if mode=="foreign_battery":
                manual["last_qualified_measurement"]["battery_id"]="other"
            elif mode=="missing_off":
                manual["native_off_confirmation"]=None
            elif mode=="foreign_session":
                manual["native_off_confirmation"]["session"]="other"
            elif mode=="native_on":
                manual["native_off_confirmation"]["values"]["output_on"]=1.
            else:
                manual["last_qualified_measurement"]["values"]["sg_cell_2"]=None
            with self.subTest(mode=mode):
                self.assertIsNone(original_capacity_step_boundary(
                    published,modified,
                    host._research_sequence_cursor.completed_discharge_sessions,
                    "post_measurement_main",
                    session_id=host._v2_trace_session_id))
        for t in (615.,620.,625.):
            begun=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",begun.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None)=="post_measurement_main":
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_measurement_main")
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)

    async def test_original_d18_analysis_can_terminate_without_extra_charge(self):
        # A reviewed ANALYSIS choice may conclude maintenance rather than
        # initiating the next expensive full charging visit automatically.
        doc=reviewed_passive_recharge(6)
        next(s for s in doc["stages"]
             if s["id"]=="post_step_analysis")["transitions"][0]["when"]={
                 "stage":"bounded_step","status":"GOAL_REACHED"}
        self.research.save(doc)
        self.pending.research_program_version=6
        host=await self.start_real_step()
        initial_enable_count=sum(
            x[0]=="enable" for x in self.app.execution_port.physical)
        for t in (545.,550.,555.,560.,565.,570.,575.,580.,585.,590.):
            output=self.app.execution_port.hass.live["switch"]=="on"
            response=await self.finish_tick(
                t,output=output,current=.5 if output else 0.)
            self.assertNotIn("RESEARCH_STOP",response.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="disposition":
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,
            "disposition")
        self.assertIsNone(host._research_native_stage_binding)
        self.assertEqual(sum(x[0]=="enable" for x in
                             self.app.execution_port.physical),
                         initial_enable_count)
        completed=await self.finish_tick(595.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",completed.get("log_event",""))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual(history[-2]["stage"],"post_step_analysis")
        self.assertEqual(
            history[-2]["condition_evaluations"][0]["status"],"NO_MATCH")
        self.assertEqual(history[-1]["stage"],"disposition")
        self.assertEqual(history[-1]["observed"][
            "service_disposition"]["recommended_next_action"],"REVIEW")
        self.assertTrue(history[-1]["observed"][
            "service_disposition"]["requires_model_recharge_before_return"])
        self.assertFalse(history[-1]["observed"][
            "service_disposition"]["may_start_next_charge"])
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)

    async def test_full_manufacturer_finish_and_second_capacity_after_passive_science_review(self):
        # Original source-only model owners: manufacturer D08 FINISH, D063
        # actual REST, paired D18 FULL, then the third independent MODEL MAIN.
        # A compared Qout does not prove that the bounded Step removed sulfate.
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        import aiosqlite
        import database
        from application.main_finish_continuation import (
            request_main_finish_off,commit_verified_main_off_to_finish)
        from application.main_post_off_rest_receipt import (
            persist_normal_terminal_off_observation)
        from application.research_capacity_preparation import (
            CapacityPreparationSources)
        from application.research_capacity_comparison import (
            IndependentCapacityPairReview)
        from runtime.charge.observability.voltage_relaxation import (
            VoltageRelaxationRecorder)
        from tests.test_voltage_relaxation import context,sample as rest_sample
        def independently_comparable(
                battery_id,first_id,second_id,profile,
                first_charge,first_rest,second_charge,second_rest,
                first_measurement,second_measurement):
            return IndependentCapacityPairReview(
                battery_id,first_id,second_id,profile.method_reference,
                "virtual:independent-comparable-protocol",True,True,
                first_absolute_uncertainty_ah=.001,
                second_absolute_uncertainty_ah=.001,
                minimum_practical_gain_ah=.05,
                minimum_relevant_loss_ah=.05)
        self.app._research_capacity_sources=CapacityPreparationSources(
            None,self.review_model,self.review_isolation,
            independently_comparable)
        host=await self.through_passive_and_original_native()
        original_sid=host._v2_trace_session_id
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+620.,
            voltage=14.,current=.2,ah=.12))
        off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=off.native_off_witness_reference,
            observed_at_s=self.wall_base+621.)
        began=await self.finish_tick(625.,output=False)
        self.assertNotIn("RESEARCH_STOP",began.get("log_event",""))
        for t in (635.,695.,755.,815.,875.,935.):
            live=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",live.get("log_event",""))
        original=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return original(controller,witness=witness,
                            observed_at_s=observed_at_s,
                            session_file=self.session_file)
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminated=await self.finish_tick(937.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminated.get("log_event",""))
        self.assertEqual(
            host._research_finish_completion.native_stage_id,
            "post_measurement_main")
        self.assertFalse(host._model_finish_watchdog_armed)
        advanced=await self.finish_tick(940.,output=False)
        self.assertIn("post_measurement_main -> post_measurement_finish",
                      advanced.get("log_event",""))
        advanced=await self.finish_tick(945.,output=False)
        self.assertIn("post_measurement_finish -> post_measurement_rest",
                      advanced.get("log_event",""))
        charge=host._research_sequence_cursor.pending_capacity_charge
        self.assertIsNotNone(charge)
        self.assertEqual(len(self.model_reviews),2)
        path=Path(database.DB_PATH).with_name("voltage_relaxation.db")
        async with aiosqlite.connect(path) as db:
            recorder=VoltageRelaxationRecorder()
            for stamp in (950.,980.,1010.):
                await self.finish_tick(stamp,output=False)
                kw=context(live=rest_sample(v=13.1,temp=22.),
                    stage="Done",now=self.wall_base+stamp,
                    epoch=charge.completed_at_s,
                    session=charge.charge_session_reference,next_stage="DONE")
                kw["safe_wait_stage"]="Done"
                kw["battery_id"]="efb-70"
                await recorder.observe(db,**kw)
        done=await self.finish_tick(1015.,output=False)
        self.assertIn("post_measurement_rest -> post_measurement_load",
                      done.get("log_event",""))
        for stamp in (1020.,1025.,1030.,1035.,1040.,1045.):
            response=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",response.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="final_main":
                break
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","native_main","reviewed_finish","rest","load",
            "bounded_step","post_step_rest","post_step_analysis",
            "post_measurement_main","post_measurement_finish",
            "post_measurement_rest","post_measurement_load"])
        compared=history[-1]["observed"]["capacity_comparison"]
        self.assertEqual(compared["status"],"COMPARABLE_REVIEWED")
        self.assertFalse(compared["automatically_proves_recovery"])
        self.assertEqual(len(compared["intervening_original_steps"]),1)
        self.assertEqual(
            compared["intervening_original_steps"][0]["stage_id"],
            "bounded_step")
        self.assertEqual(
            compared["observed_change_assessment"]["status"],
            "OBSERVED_CHANGE_WITHIN_REVIEWED_EQUIVALENCE_BAND")
        self.assertFalse(compared["observed_change_assessment"][
            "causal_recovery_proven"])
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        self.assertEqual(host._v2_trace_session_id,original_sid)
        for t in (1050.,1055.,1060.):
            response=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",response.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None)=="final_main":
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,"final_main")
        self.assertEqual([x[0] for x in self.edge],
                         ["arm","clear","arm","clear"])
        # The programme must also FINISH its third manufacturer charge;
        # passing the second CAPACITY is not itself a terminal disposition.
        final_actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=final_actions,now=self.wall_base+1070.,
            voltage=14.,current=.2,ah=.15))
        third_off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=third_off.native_off_witness_reference,
            observed_at_s=self.wall_base+1071.)
        started_final=await self.finish_tick(1075.,output=False)
        self.assertNotIn("RESEARCH_STOP",started_final.get("log_event",""))
        for t in (1085.,1145.,1205.,1265.,1325.,1385.):
            ongoing=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",ongoing.get("log_event",""))
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminal_final=await self.finish_tick(1387.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal_final.get("log_event",""))
        self.assertEqual(host._research_finish_completion.native_stage_id,
                         "final_main")
        self.assertFalse(host._model_finish_watchdog_armed)
        bridge=await self.finish_tick(1390.,output=False)
        self.assertIn("final_main -> final_finish",bridge.get("log_event",""))
        bridge=await self.finish_tick(1395.,output=False)
        self.assertIn("final_finish -> disposition",bridge.get("log_event",""))
        finished=await self.finish_tick(1400.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",finished.get("log_event",""))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual(history[-2]["stage"],"final_finish")
        self.assertEqual(history[-1]["stage"],"disposition")
        self.assertTrue(history[-1]["observed"][
            "service_disposition"]["programme_method_finished"])
        self.assertEqual(history[-1]["observed"][
            "service_disposition"]["original_completed_capacity_visits"],2)
        self.assertFalse(history[-1]["observed"][
            "service_disposition"]["requires_model_recharge_before_return"])
        self.assertFalse(history[-1]["observed"][
            "service_disposition"]["battery_return_to_service_proven"])
        self.assertFalse(history[-1]["observed"][
            "service_disposition"]["chemical_restoration_proven"])
        self.assertFalse(history[-1]["observed"][
            "service_disposition"]["may_start_next_charge"])
        self.assertEqual([x[0] for x in self.edge],[
            "arm","clear","arm","clear","arm","clear"])
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)

    async def test_missing_passive_original_r18_denies_current_guard_reset(self):
        host=await self.through_passive_and_original_native()
        durable=read_canonical_session(self.session_file)
        program=durable["research_composite_session_v1"]["program_snapshot"]
        sid=host._v2_trace_session_id
        sessions=host._research_sequence_cursor.completed_discharge_sessions
        for damage in ("lost_step_off","lost_rest_source","lost_analysis_off",
                       "skipped_visit","unexpected_route","partial_load",
                       "wrong_original_session"):
            changed=deepcopy(durable)
            events=changed["research_composite_session_v1"]["stage_results"]
            if damage=="lost_step_off":
                events[-3]["verified_off_reference"]=None
            elif damage=="lost_rest_source":
                events[-2]["observed"]["last_qualified_measurement"]["quality"]="unqualified"
            elif damage=="lost_analysis_off":
                events[-1]["observed"]["last_qualified_measurement"]["values"]["output_on"]=1.
            elif damage=="skipped_visit":
                events[-1]["visit"]=2
                events[-1]["observed"]["last_qualified_measurement"]["visit"]=2
            elif damage=="unexpected_route":
                events[-2]["next_stage"]="disposition"
            elif damage=="partial_load":
                events[-4]["observed"]["discharge"]["finalized_result"]="PARTIAL_PROTOCOL_RESULT"
            else:
                events[-1]["observed"]["last_qualified_measurement"]["session"]="wrong-visit-session"
            with self.subTest(damage=damage):
                self.assertIsNone(original_capacity_step_boundary(
                    program,events,sessions,"post_measurement_main",
                    session_id=sid))

if __name__=="__main__":
    import unittest
    unittest.main()
