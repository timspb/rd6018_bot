"""D34.12 positive original D18 CAPACITY -> paired Step -> Native MODEL.

Step executes through existing original durable recipe owner + same RD port.
BW/XH are synthetic; no hardware acceptance, chemical result or field claim.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock,patch

import aiosqlite
import database

from application.main_finish_continuation import (
    request_main_finish_off,commit_verified_main_off_to_finish)
from application.research_capacity_preparation import CapacityPreparationSources
from application.research_capacity_comparison import IndependentCapacityPairReview
from application.main_post_off_rest_receipt import persist_normal_terminal_off_observation
from runtime.charge.observability.voltage_relaxation import VoltageRelaxationRecorder
from tests.test_voltage_relaxation import context,sample as rest_sample

from tests.test_d34_repeated_manufacturer_finish import (
    RepeatedManufacturerFinish,complete_model_program,
)
from runtime.discharge.cdc_interlock import ChargePath,OutputState


def with_bounded_step(version=4):
    program=complete_model_program(version)
    stages=program["stages"]
    index=next(i for i,s in enumerate(stages) if s["id"]=="load")
    stages.insert(index+1,{
        "id":"bounded_step","operation":"step",
        "recipe":{"name":"bounded_step","version":1},
        "limits":{"max_s":75.,"voltage_v":15.5,
                  "current_a":2.,"max_sample_gap_s":10.},
    })
    program["limits"]["max_total_s"]=40000.
    return program


class PostloadStepComposition(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await RepeatedManufacturerFinish.asyncSetUp(self)
        self.app._user_recipe_catalog.library.save({
            "id":"bounded_step","version":1,
            "steps":[
                {"action":"set","params":{"voltage_v":14.4,"current_a":1.5},
                 "until":{"after_seconds":10.}},
                {"action":"off","params":{},"until":{"after_seconds":1.}},
            ],
        })
        self.research.save(with_bounded_step(4))
        self.pending.research_program_version=4

    async def asyncTearDown(self):
        await RepeatedManufacturerFinish.asyncTearDown(self)

    def review_model(self,*args):
        return RepeatedManufacturerFinish.review_model(self,*args)

    def review_isolation(self,*args):
        return RepeatedManufacturerFinish.review_isolation(self,*args)

    async def finish_tick(self,*args,**kwargs):
        return await RepeatedManufacturerFinish.finish_tick(self,*args,**kwargs)

    async def record_original_rest(self,*args,**kwargs):
        return await RepeatedManufacturerFinish.record_original_rest(self,*args,**kwargs)

    async def prepare_original_capacity(self):
        return await RepeatedManufacturerFinish.prepare_original_capacity(self)

    async def start_real_step(self):
        host=await self.prepare_original_capacity()
        for stamp in (505.,510.,515.,520.,525.,530.):
            outcome=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="bounded_step":
                break
        self.assertEqual(self.paired.path,ChargePath.OPEN)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,"bounded_step")
        initial=await self.finish_tick(535.,output=False)
        self.assertIn("CHARGE_PATH_PENDING",initial.get("log_event",""))
        self.assertIsNone(host._research_stage_binding)
        self.assertEqual(self.paired.path,ChargePath.CLOSED)
        started=await self.finish_tick(540.,output=False)
        self.assertNotIn("RESEARCH_STOP",started.get("log_event",""))
        self.assertIsNotNone(host._research_stage_binding)
        self.assertEqual(self.app.execution_port.hass.live["switch"],"on")
        return host

    async def through_real_step(self):
        host=await self.start_real_step()
        for stamp in (545.,550.,555.,560.,565.,570.):
            output=self.app.execution_port.hass.live["switch"]=="on"
            outcome=await self.finish_tick(
                stamp,output=output,current=.5 if output else 0.)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="post_measurement_main":
                break
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,"post_measurement_main")
        step_event=host._research_sequence_cursor.research_stage_history[-1]
        self.assertEqual(step_event["stage"],"bounded_step")
        self.assertEqual(step_event["outcome"],"COMPLETED")
        self.assertTrue(step_event["verified_off_reference"].startswith("execution-port-off:"))
        self.assertIs(self.paired.bw,OutputState.OFF)
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        return host

    async def test_real_paired_step_between_capacity_and_full_finish(self):
        host=await self.through_real_step()
        prior=host._v2_trace_session_id
        for stamp in (575.,580.,585.):
            outcome=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None)=="post_measurement_main":
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,"post_measurement_main")
        self.assertEqual(host._v2_trace_session_id,prior)
        self.assertIsNone(host._step_recipe_session_identity)
        self.assertIs(self.paired.path,ChargePath.CLOSED)
        self.assertEqual(self.paired.actions.count("BW_ON"),1)

    async def test_lost_xh_path_during_active_step_stops_program(self):
        host=await self.through_real_step()
        # First step has already completed and returned a real OFF witness.
        # Restarting it is forbidden, even when contacts are still closed.
        self.assertIsNone(host._research_stage_binding)
        self.assertIs(self.paired.bw,OutputState.OFF)

    async def test_xh_path_lost_during_energized_step_forces_original_paired_stop(self):
        host=await self.start_real_step()
        old=len(self.app.execution_port.physical)
        self.paired.path=ChargePath.OPEN
        result=await self.finish_tick(545.,output=True,current=.5)
        self.assertIn("original_step_paired_charge_path_lost",
                      result.get("log_event",""))
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(self.paired.bw,OutputState.OFF)
        self.assertEqual(self.app.execution_port.hass.live["switch"],"off")
        self.assertFalse(any(x[0]=="enable" for x in
                             self.app.execution_port.physical[old:]))

    async def test_full_manufacturer_finish_after_real_bounded_step_and_second_capacity(self):
        def independent_comparison(battery_id,first_id,second_id,profile,
                                   first_charge,first_rest,second_charge,second_rest,
                                   first_measurement,second_measurement):
            # Synthetic external scientific review, not a sensor or owner.
            return IndependentCapacityPairReview(
                battery_id,first_id,second_id,profile.method_reference,
                "virtual:independent-comparable-protocol",True,True,
                first_absolute_uncertainty_ah=.001,
                second_absolute_uncertainty_ah=.001,
                minimum_practical_gain_ah=.05,
                minimum_relevant_loss_ah=.05)
        self.app._research_capacity_sources=CapacityPreparationSources(
            None,self.review_model,self.review_isolation,independent_comparison)
        host=await self.through_real_step()
        sid=host._v2_trace_session_id
        for stamp in (575.,580.,585.):
            outcome=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None)=="post_measurement_main":
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_measurement_main")
        self.assertIsNone(host._step_recipe_session_identity)
        self.assertEqual(host._v2_trace_session_id,sid)
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+590.,
            voltage=14.,current=.2,ah=.12))
        off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=off.native_off_witness_reference,
            observed_at_s=self.wall_base+591.)
        active=await self.finish_tick(595.,output=False)
        self.assertNotIn("RESEARCH_STOP",active.get("log_event",""))
        for t in (605.,665.,725.,785.,845.,905.):
            observed=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",observed.get("log_event",""))
        original=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return original(controller,witness=witness,
                            observed_at_s=observed_at_s,
                            session_file=self.session_file)
        with patch("application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
                   side_effect=exact):
            terminal=await self.finish_tick(907.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        self.assertEqual(host._research_finish_completion.native_stage_id,
                         "post_measurement_main")
        self.assertFalse(host._model_finish_watchdog_armed)
        advanced=await self.finish_tick(910.,output=False)
        self.assertIn("post_measurement_main -> post_measurement_finish",
                      advanced.get("log_event",""))
        advanced=await self.finish_tick(915.,output=False)
        self.assertIn("post_measurement_finish -> post_measurement_rest",
                      advanced.get("log_event",""))
        charge=host._research_sequence_cursor.pending_capacity_charge
        self.assertIsNotNone(charge)
        self.assertEqual(len(self.model_reviews),2)
        path=Path(database.DB_PATH).with_name("voltage_relaxation.db")
        async with aiosqlite.connect(path) as db:
            recorder=VoltageRelaxationRecorder()
            for stamp in (920.,950.,980.):
                await self.finish_tick(stamp,output=False)
                kw=context(live=rest_sample(v=13.1,temp=22.),
                    stage="Done",now=self.wall_base+stamp,
                    epoch=charge.completed_at_s,
                    session=charge.charge_session_reference,next_stage="DONE")
                kw["safe_wait_stage"]="Done"
                kw["battery_id"]="efb-70"
                await recorder.observe(db,**kw)
        done=await self.finish_tick(985.,output=False)
        self.assertIn("post_measurement_rest -> post_measurement_load",
                      done.get("log_event",""))
        for stamp in (990.,995.,1000.,1005.,1010.,1015.):
            response=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",response.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="final_main":
                break
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        self.assertEqual(host._v2_trace_session_id,sid)
        events=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in events],[
            "diagnose","native_main","reviewed_finish","rest","load",
            "bounded_step","post_measurement_main","post_measurement_finish",
            "post_measurement_rest","post_measurement_load"])
        self.assertEqual(events[5]["outcome"],"COMPLETED")
        self.assertTrue(events[5]["verified_off_reference"].startswith(
            "execution-port-off:"))
        compared=events[-1]["observed"]["capacity_comparison"]
        self.assertEqual(compared["status"],"COMPARABLE_REVIEWED")
        self.assertFalse(compared["automatically_proves_recovery"])
        self.assertEqual(len(compared["intervening_original_steps"]),1)
        step=compared["intervening_original_steps"][0]
        self.assertEqual(step["stage_id"],"bounded_step")
        self.assertEqual(step["original_pinned_recipe_id"],"bounded_step")
        self.assertTrue(step["original_physical_off_reference"].startswith(
            "execution-port-off:"))
        self.assertFalse(step["chemical_effect_established"])
        self.assertFalse(step["causal_capacity_recovery_proven"])
        assessment=compared["observed_change_assessment"]
        self.assertEqual(assessment["status"],
                         "OBSERVED_CHANGE_WITHIN_REVIEWED_EQUIVALENCE_BAND")
        self.assertFalse(assessment["causal_recovery_proven"])
        self.assertFalse(assessment["functional_sufficiency_proven"])
        for t in (1020.,1025.,1030.):
            response=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",response.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None)=="final_main":
                break
        self.assertEqual(host._research_native_stage_binding.stage_id,"final_main")
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual([x[0] for x in self.edge],["arm","clear","arm","clear"])

    async def test_original_guard_epoch_and_finish_retirement_follow_actual_step_off(self):
        from runtime.charge.strategy.main_current_guard import MainCurrentGuard
        from runtime.charge.programs.research_main_epoch import independent_main_epoch_evidence
        from runtime.charge.programs.research_step_retirement import original_model_finish_step_retired
        from runtime.charge.persistence import read_canonical_session
        host=await self.through_real_step()
        saved=read_canonical_session(self.session_file)
        sid=host._v2_trace_session_id
        old=MainCurrentGuard.start(
            session_id=sid,battery_id="efb-70",
            segment_id=sid+":MAIN:first",
            capacity_ah=70.,recipe_initial_current_a=7.)
        new=old.next_independent_main(
            segment_id=sid+":MAIN:post_measurement_main:1",
            allowed_current_a=7.)
        self.assertTrue(independent_main_epoch_evidence(saved,old,new))
        self.assertTrue(original_model_finish_step_retired(saved,saved))
        for damage in ("lost_step_off","step_still_running","lost_bw_off","partial_load"):
            changed=deepcopy(saved)
            stages=changed["research_composite_session_v1"]["stage_results"]
            if damage=="lost_step_off":
                stages[-1]["verified_off_reference"]=None
            elif damage=="step_still_running":
                stages[-1]["outcome"]="REVIEW_REQUIRED"
            elif damage=="lost_bw_off":
                stages[-2]["observed"]["discharge"]["bw_off_reference"]=None
            else:
                stages[-2]["observed"]["discharge"][
                    "finalized_result"]="PARTIAL_PROTOCOL_RESULT"
            with self.subTest(damage=damage):
                self.assertFalse(independent_main_epoch_evidence(changed,old,new))
                self.assertFalse(original_model_finish_step_retired(changed,changed))

    async def test_two_real_original_step_visits_use_existing_d18_visit_budget(self):
        from runtime.charge.programs.research_postload_step import (
            postload_step_ids,original_capacity_step_boundary)
        program=with_bounded_step(5)
        step=next(x for x in program["stages"] if x["id"]=="bounded_step")
        step["max_visits"]=2
        step["transitions"]=[
            {"to":"bounded_step",
             "when":{"stage":"bounded_step","status":"COMPLETED"}},
            {"to":"post_measurement_main"}]
        step["on_repeat_exhausted"]="post_measurement_main"
        self.research.save(program)
        self.pending.research_program_version=5
        host=await self.prepare_original_capacity()
        for stamp in (505.,510.,515.,520.,525.,530.):
            outcome=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference=="bounded_step":
                break
        visited=[]
        for stamp in (535.,540.,545.,550.,555.,560.,565.,570.,
                      575.,580.,585.,590.,595.,600.,605.,610.):
            current=host._research_sequence_cursor
            if current.plan.steps[current.position].reference!="bounded_step":
                break
            output=self.app.execution_port.hass.live["switch"]=="on"
            result=await self.finish_tick(
                stamp,output=output,current=.5 if output else 0.)
            self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
        events=host._research_sequence_cursor.research_stage_history
        steps=[x for x in events if x["stage"]=="bounded_step"]
        self.assertEqual(len(steps),2)
        self.assertEqual([x["visit"] for x in steps],[1,2])
        self.assertEqual([x["outcome"] for x in steps],["COMPLETED","COMPLETED"])
        self.assertNotEqual(steps[0]["verified_off_reference"],
                            steps[1]["verified_off_reference"])
        self.assertEqual(host._research_sequence_cursor.plan.steps[
            host._research_sequence_cursor.position].reference,"post_measurement_main")
        self.assertEqual(postload_step_ids(
            self.research.load("nir_model_capacity",5),
            "post_measurement_main"),("bounded_step",))
        self.assertIsNotNone(original_capacity_step_boundary(
            self.research.load("nir_model_capacity",5),
            events,host._research_sequence_cursor.completed_discharge_sessions,
            "post_measurement_main"))
        # Repetition was genuinely limited by one original D18 max_visits,
        # not the number of Python stage adapters or an invented new timer.
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertTrue(all(s["verified_off_reference"].startswith(
            "execution-port-off:") for s in steps))
        pending=await self.finish_tick(615.,output=False)
        self.assertNotIn("RESEARCH_STOP",pending.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "post_measurement_main")

    async def test_generic_normal_step_cannot_impersonate_unreviewed_recovery_method(self):
        from application.research_program_start import prepare_research_start
        # A pinned experimental Step in a NORMAL service programme cannot
        # self-authorise a higher-than-model recovery target. No real ON.
        self.app._user_recipe_catalog.library.save({
            "id":"unreviewed_high_v","version":1,
            "steps":[
                {"action":"set","params":{"voltage_v":15.2,
                                          "current_a":1.5},
                 "until":{"after_seconds":10.}},
                {"action":"off","params":{},"until":{"after_seconds":1.}},
            ]})
        document=with_bounded_step(5)
        step=next(x for x in document["stages"] if x["id"]=="bounded_step")
        step["recipe"]["name"]="unreviewed_high_v"
        self.research.save(document)
        self.pending.research_program_version=5
        with self.assertRaisesRegex(ValueError,"separate recovery method review"):
            prepare_research_start(self.app,self.pending)
        self.assertEqual(self.app.execution_port.physical,[])
        self.assertFalse(self.session_file.exists())

    async def test_negative_unverified_intermediate_step_prevents_guard_reset(self):
        from runtime.charge.programs.research_postload_step import (
            original_capacity_step_boundary,postload_step_ids)
        doc=self.research.load("nir_model_capacity",4)
        self.assertEqual(postload_step_ids(doc,"post_measurement_main"),
                         ("bounded_step",))
        self.assertIsNone(original_capacity_step_boundary(
            doc,[],[],"post_measurement_main"))


if __name__=="__main__":
    import unittest
    unittest.main()
