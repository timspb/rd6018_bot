"""D34.11 original FINISH per independent Native charge visit.

All model/edge/BW telemetry is synthetic; original execution pathways are
actually used. No physical node104 or BW/XH devices are controlled.
"""
from __future__ import annotations

from copy import deepcopy
from unittest.mock import patch
from unittest import IsolatedAsyncioTestCase
from types import SimpleNamespace
import aiosqlite
import database

from tests import test_d34_one_start_original_capacity as base
from tests.test_d34_single_start_manufacturer_finish import (
    composed_finish,ResearchSingleStartManufacturerFinish,
)
from tests.test_voltage_relaxation import context,sample as rest_sample
from runtime.charge.observability.voltage_relaxation import VoltageRelaxationRecorder
from application.main_finish_continuation import (
    request_main_finish_off,commit_verified_main_off_to_finish,
)
from application.main_post_off_rest_receipt import persist_normal_terminal_off_observation
from application.research_capacity_preparation import CapacityPreparationSources
from runtime.discharge.cdc_interlock import OutputState,ChargePath
from pathlib import Path


def complete_model_program(version=3):
    doc=base.program_document(version)
    doc["limits"]["max_total_s"]=40000.
    doc["limits"]["max_transitions"]=35
    initial=doc["stages"]
    extra=[]
    for name in ("post_measurement","final"):
        native=deepcopy(initial[1]);native["id"]=name+"_main"
        finish=deepcopy(initial[2]);finish["id"]=name+"_finish"
        extra.extend((native,finish))
        if name=="post_measurement":
            rest=deepcopy(initial[3]);rest["id"]=name+"_rest"
            load=deepcopy(initial[4]);load["id"]=name+"_load"
            extra.extend((rest,load))
    initial[-1:-1]=extra
    return doc


class RepeatedManufacturerFinish(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await base.OriginalCapacitySingleStart.asyncSetUp(self)
        self.research.save(complete_model_program(3))
        self.pending.research_program_version=3
        self.app._research_capacity_sources=CapacityPreparationSources(
            None,self.review_model,self.review_isolation)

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

    async def prepare_original_capacity(self):
        return await base.OriginalCapacitySingleStart.prepare_original_capacity(self)

    async def second_charge(self):
        host=await self.prepare_original_capacity()
        for stamp in (505.,510.,515.,520.,525.,530.):
            outcome=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="post_measurement_main":
                break
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertIs(self.paired.path,ChargePath.OPEN)
        pending=await self.finish_tick(535.,output=False)
        self.assertIn("CHARGE_PATH_PENDING",pending.get("log_event",""))
        outcome=await self.finish_tick(540.,output=False)
        self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,"post_measurement_main")
        self.assertIs(self.paired.path,ChargePath.CLOSED)
        self.assertEqual(sum(a[0]=="enable" for a in self.app.execution_port.physical),3)
        self.assertIsNone(host._step_recipe_session_identity)
        self.assertIsNone(host._research_finish_completion)
        plan=host._research_model_finish_plan
        self.assertIsNotNone(plan)
        self.assertNotEqual(plan.state_path.name,"finish_runner.json")
        self.assertEqual(plan,host._research_finish_visit_plans.for_native(
            "post_measurement_main"))
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+545.,
            voltage=14.,current=.2,ah=.12))
        off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=off.native_off_witness_reference,
            observed_at_s=self.wall_base+546.)
        outcome=await self.finish_tick(550.,output=False)
        self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
        for t in (560.,620.,680.,740.,800.,860.):
            result=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
        original=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return original(controller,witness=witness,
                            observed_at_s=observed_at_s,
                            session_file=self.session_file)
        with patch("application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
                   side_effect=exact):
            result=await self.finish_tick(862.,output=False)
        self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
        self.assertIsNotNone(host._research_finish_completion)
        self.assertEqual(host._research_finish_completion.native_stage_id,
                         "post_measurement_main")
        self.assertEqual(host._research_finish_completion.finish_stage_id,
                         "post_measurement_finish")
        self.assertFalse(host._model_finish_watchdog_armed)
        advanced=await self.finish_tick(865.,output=False)
        self.assertIn("post_measurement_main -> post_measurement_finish",
                      advanced.get("log_event",""))
        advanced=await self.finish_tick(870.,output=False)
        self.assertIn("post_measurement_finish -> post_measurement_rest",
                      advanced.get("log_event",""))
        return host

    async def test_original_finishes_per_visit_after_full_capacity(self):
        host=await self.second_charge()
        events=host._research_sequence_cursor.research_stage_history
        finishes=[e for e in events if e["stage"].endswith("finish")]
        self.assertEqual(len(finishes),2)
        first=finishes[0]["observed"]["model_finish"]
        second=finishes[1]["observed"]["model_finish"]
        self.assertTrue(first["watchdog_clear_confirmed"])
        self.assertTrue(second["watchdog_clear_confirmed"])
        self.assertEqual(first["session_id"],second["session_id"])
        self.assertNotEqual(first["terminal_off_witness"],second["terminal_off_witness"])
        self.assertNotEqual(first["endpoint_off_witness"],second["endpoint_off_witness"])
        self.assertEqual([x[0] for x in self.edge],["arm","clear","arm","clear"])
        self.assertNotEqual(self.edge[0][1],self.edge[2][1])
        self.assertTrue(host._research_finish_visit_plans.for_native(
            "post_measurement_main").state_path.exists())

    async def test_second_finishes_and_d063_rest_before_second_capacity(self):
        host=await self.second_charge()
        charge=host._research_sequence_cursor.pending_capacity_charge
        self.assertIsNotNone(charge)
        self.assertEqual(len(self.model_reviews),2)
        path=Path(database.DB_PATH).with_name("voltage_relaxation.db")
        async with aiosqlite.connect(path) as db:
            recorder=VoltageRelaxationRecorder()
            for stamp in (875.,905.,935.):
                await self.finish_tick(stamp,output=False)
                kw=context(live=rest_sample(v=13.1,temp=22.),
                    stage="Done",now=self.wall_base+stamp,
                    epoch=charge.completed_at_s,
                    session=charge.charge_session_reference,next_stage="DONE")
                kw["safe_wait_stage"]="Done"
                kw["battery_id"]="efb-70"
                await recorder.observe(db,**kw)
        done=await self.finish_tick(940.,output=False)
        self.assertIn("post_measurement_rest -> post_measurement_load",
                      done.get("log_event",""))
        for stamp in (945.,950.,955.,960.,965.,970.):
            result=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="final_main":
                break
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        # The third original FINISH model is a distinct immutable visit.
        await self.finish_tick(975.,output=False)
        result=await self.finish_tick(980.,output=False)
        self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,"final_main")
        self.assertIsNone(host._step_recipe_session_identity)
        self.assertEqual(host._research_model_finish_plan,
                         host._research_finish_visit_plans.for_native("final_main"))
        self.assertEqual([x[0] for x in self.edge],["arm","clear","arm","clear"])
        last_plan=host._research_model_finish_plan
        self.assertNotEqual(
            last_plan.state_path,
            host._research_finish_visit_plans.for_native(
                "post_measurement_main").state_path)
        self.assertNotEqual(
            last_plan.journal_path,
            host._research_finish_visit_plans.for_native(
                "post_measurement_main").journal_path)
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+985.,
            voltage=14.,current=.2,ah=.23))
        off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=off.native_off_witness_reference,
            observed_at_s=self.wall_base+986.)
        outcome=await self.finish_tick(990.,output=False)
        self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
        for t in (1000.,1060.,1120.,1180.,1240.,1300.):
            outcome=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
        original=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return original(controller,witness=witness,
                            observed_at_s=observed_at_s,
                            session_file=self.session_file)
        with patch("application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
                   side_effect=exact):
            terminal=await self.finish_tick(1302.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        self.assertEqual(host._research_finish_completion.native_stage_id,"final_main")
        self.assertEqual(host._research_finish_completion.finish_stage_id,"final_finish")
        advanced=await self.finish_tick(1305.,output=False)
        self.assertIn("final_main -> final_finish",advanced.get("log_event",""))
        advanced=await self.finish_tick(1310.,output=False)
        self.assertIn("final_finish -> disposition",advanced.get("log_event",""))
        completed=await self.finish_tick(1315.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",completed.get("log_event",""))
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        self.assertEqual(sum(a[0]=="enable" for a in self.app.execution_port.physical),6)
        self.assertEqual([x[0] for x in self.edge],
                         ["arm","clear","arm","clear","arm","clear"])
        events=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in events],[
            "diagnose","native_main","reviewed_finish","rest","load",
            "post_measurement_main","post_measurement_finish",
            "post_measurement_rest","post_measurement_load",
            "final_main","final_finish","disposition"])
        initial=[event["observed"]["native_initial"] for event in events
                 if event["stage"] in (
                     "native_main","post_measurement_main","final_main")]
        self.assertEqual(len(initial),3)
        self.assertEqual(
            [x["stage_id"] for x in initial],
            ["native_main","post_measurement_main","final_main"])
        self.assertEqual(len({x["session_id"] for x in initial}),1)
        self.assertEqual(len({x["observed_at_s"] for x in initial}),3)
        self.assertTrue(all(x["original_pre_on_off_verified"] for x in initial))
        self.assertTrue(all(x["battery_voltage_v"]>0 for x in initial))
        self.assertTrue(all(x["method_initial_current_a"]>0 for x in initial))
        model_off=[event["observed"]["model_finish"]["terminal_off_witness"]
                   for event in events if event["stage"] in (
                       "reviewed_finish","post_measurement_finish","final_finish")]
        self.assertEqual(len(set(model_off)),3)

    async def test_unqualified_finished_step_cannot_disappear(self):
        from runtime.charge.persistence import read_canonical_session
        from runtime.charge.programs.research_step_retirement import original_model_finish_step_retired
        host=await self.prepare_original_capacity()
        previous=read_canonical_session(self.session_file)
        self.assertIsNotNone(previous.get("step_recipe_selection_v1"))
        self.assertFalse(original_model_finish_step_retired(previous,previous))
        for t in (505.,510.,515.,520.,525.,530.):
            await self.finish_tick(t,output=False)
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="post_measurement_main":
                break
        previous=read_canonical_session(self.session_file)
        self.assertTrue(original_model_finish_step_retired(previous,previous))
        bad=deepcopy(previous)
        for event in bad["research_composite_session_v1"]["stage_results"]:
            if event["stage"]=="reviewed_finish":
                event["observed"]["model_finish"]["watchdog_clear_confirmed"]=False
        self.assertFalse(original_model_finish_step_retired(bad,bad))

    async def test_missing_second_finish_edge_readback_halts_no_second_step_enable(self):
        from unittest.mock import AsyncMock
        host=await self.prepare_original_capacity()
        for stamp in (505.,510.,515.,520.,525.,530.):
            await self.finish_tick(stamp,output=False)
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="post_measurement_main":
                break
        await self.finish_tick(535.,output=False)
        await self.finish_tick(540.,output=False)
        self.assertEqual(self.app.execution_port.physical[-1][0],"enable")
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+545.,
            voltage=14.,current=.2,ah=.2))
        off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=off.native_off_witness_reference,
            observed_at_s=self.wall_base+546.)
        before=sum(x[0]=="enable" for x in self.app.execution_port.physical)
        uncertain=AsyncMock(return_value=None)
        self.app.execution_port.execute_model_finish_watchdog_action=uncertain
        denied=await self.finish_tick(550.,output=False)
        self.assertIn("RESEARCH_STOP",denied.get("log_event",""))
        self.assertEqual(sum(x[0]=="enable" for x in self.app.execution_port.physical),before)
        await self.finish_tick(560.,output=False)
        self.assertEqual(uncertain.await_count,1)
        self.assertTrue(host._research_sequence_cursor.halted)


if __name__=="__main__":
    import unittest
    unittest.main()
