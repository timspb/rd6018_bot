"""Original D34 ONE START: model-reviewed Native MAIN/FINISH owner handoff.

Synthetic model/battery/edge/ESP, no node104, no actual hardware admission.
FINISH is executed by existing D08 runner, not D34 current-tail emulation.
"""
from __future__ import annotations

from dataclasses import asdict,replace
from pathlib import Path
import time
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock,patch

import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,
)
from pb_domain import BatteryIdentity,BatteryChemistry,ChargeIntent,BatteryCondition
from runtime.charge.evidence.manufacturer_finish_review import FinishRequirement
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)
from tests.test_d08_manufacturer_finish_review import review
from tests.test_d08_manufacturer_finish_program import program as finish_method
from tests import test_d34_single_start_native_model as native_base
from tests import test_d34_single_start_virtual_owner as base
from application.main_finish_continuation import (
    request_main_finish_off,commit_verified_main_off_to_finish,
)
from application.start_transaction_service import start_profile_transactional_result
from application.research_finish_existing_owner import (
    reviewed_finish_pair,verified_prior_finish,ResearchFinishResult,
)
from application.research_native_existing_owner import (
    original_main_guard_owns_current_stage,
)
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation,
)
from application.charge_session_tick import run_charge_session_tick
from application.research_session_readback import inspect_existing_research_session
from tests.test_start_transaction_service import FakeMessage


def composed_finish(version:int=1):
    doc=native_base.whole_native(version)
    doc["id"]="nir_model_finish"
    doc["limits"]["max_total_s"]=7200.
    doc["stages"][1]["limits"]["max_s"]=5000.
    doc["stages"].insert(2,{
        "id":"reviewed_finish","operation":"finish",
        "method_reference":finish_method().source_reference,
        "method_profile":{
            "kind":"finish","document":asdict(finish_method())},
        "limits":{"max_s":60.,"voltage_v":15.5,"current_a":2.,
                  "temperature_c":40.,"max_sample_gap_s":10.},
    })
    return doc


def finish_native(t,*,output=False,current=0.):
    raw=base.native_at(t,output=output,current=current,mode=0)
    raw["battery_voltage"]=14.0
    raw["set_voltage_readback_v2"]=14.0
    raw["set_current_readback_v2"]=.5
    return raw


class ResearchSingleStartManufacturerFinish(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await native_base.OriginalNativeWholeProfile.asyncSetUp(self)
        await database.close_db()
        self.previous_database=database.DB_PATH
        database.DB_PATH=str(Path(self.root.name)/"manufacturer.db")
        await init_battery_registry()
        self.battery=BatteryIdentity(
            "efb-70",BatteryChemistry.EFB,70.,"Synthetic Maker","Model-77")
        await upsert_battery(self.battery,updated_at=900.)
        self.reviewed=replace(review(FinishRequirement.SEPARATE_FINISH_REQUIRED),
                              chemistry=BatteryChemistry.EFB,
                              program=finish_method())
        self.model_record=await record_service_review(
            "efb-70",intent=ChargeIntent.NORMAL,recipe_scope="default",
            reviewed_at=950.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=None,
                manufacturer_finish_review=self.reviewed))
        self.research.save(composed_finish(1))
        self.research.save(composed_finish(2))
        self.pending.research_program_id="nir_model_finish"
        self.pending.research_program_version=1
        self.edge=[]
        async def original_watchdog(*,action,request_id,budget_ms=None):
            self.edge.append((action,request_id,budget_ms))
            return {
                "armed":action=="arm","tripped":False,
                "request_id":request_id,
                "remaining_s":budget_ms/1000 if action=="arm" else 0.,
            }
        self.app.execution_port.review_model_finish_physical_envelope=AsyncMock(
            return_value={
                "through_off_upper_s":15.,
                "physical_containment_proven":True,
                "evidence_reference":"physical-edge:virtual-hard-limit",
            })
        self.app.execution_port.execute_model_finish_watchdog_action=original_watchdog

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.previous_database

    async def finish_tick(self,t,*,output=False,current=0.):
        native=finish_native(t,output=output,current=current)
        with patch("application.research_program_tick.time.monotonic",
                   return_value=float(t)),patch(
                   "application.research_program_tick.time.time",
                   return_value=float(self.wall_base+t)):
            return await run_charge_session_tick(
                self.app.charge_controller,14.,current,25.,True,
                float(t)/3600,bool(output),native_live=native,is_cc=False)

    async def complete_original_finish(self):
        version=self.pending.research_program_version
        doc=self.research.load(self.pending.research_program_id,version)
        pair=reviewed_finish_pair(doc)
        self.assertEqual((pair[0]["id"],pair[1]["id"]),
                         ("native_main","reviewed_finish"))
        msg=FakeMessage()
        admitted=await start_profile_transactional_result(
            self.app,msg,self.pending)
        self.assertTrue(admitted.started,(admitted,msg.answers))
        self.assertEqual(self.app.execution_port.physical,[])
        host=self.app.charge_controller
        plan=host._research_model_finish_plan
        self.assertIsNotNone(plan)
        self.assertEqual(plan.review,self.reviewed)
        self.assertEqual(plan.trace_session_id,host._v2_trace_session_id)
        self.assertEqual(plan.recipe.steps[0]["params"]["voltage_v"],14.)
        self.assertEqual(
            self.app.execution_port.review_model_finish_physical_envelope.await_count,
            1)
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.finish_tick(100.,output=False)
        await self.finish_tick(101.,output=False)
        self.assertEqual([x[0] for x in
                          self.app.execution_port.physical],["enable"])
        self.assertTrue(plan.valid_for(host))
        self.assertTrue(original_main_guard_owns_current_stage(host))
        main_actions={}
        from time import time as clock
        self.assertTrue(request_main_finish_off(
            host,actions=main_actions,now=self.wall_base+105.,
            voltage=14.,current=.2,ah=.1))
        self.assertTrue(main_actions["model_main_finish_off_proof_required"])
        self.assertFalse(original_main_guard_owns_current_stage(host))
        # The SAME virtual port physically switches OFF and returns its
        # original receipt; the original D08 handoff owns the next recipe.
        old=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        bound=commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=old.native_off_witness_reference,
            observed_at_s=self.wall_base+106.)
        self.assertIsNotNone(bound.manufacturer_finish_owner)
        self.assertFalse(original_main_guard_owns_current_stage(host))
        return_value=await self.finish_tick(110.,output=False)
        self.assertNotIn("RESEARCH_STOP",return_value.get("log_event",""))
        self.assertEqual([x[0] for x in self.app.execution_port.physical],
                         ["enable","off","enable"])
        self.assertEqual(self.edge[0][0],"arm")
        self.assertTrue(host._model_finish_watchdog_armed)

        # Real existing D08 FINISH owner watches fresh Native CV tail and
        # the 300-second documented hold, not a D34 synthetic stage result.
        terminal_actions=None
        for t in (120.,180.,240.,300.,360.,420.):
            terminal_actions=await self.finish_tick(
                t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",
                             terminal_actions.get("log_event",""))
        self.assertTrue(bound.manufacturer_finish_owner.endpoint_off_verified)
        self.assertEqual([x[0] for x in self.app.execution_port.physical],
                         ["enable","off","enable","off"])
        original_terminal=persist_normal_terminal_off_observation
        def exact_existing_cas(controller,*,witness,observed_at_s):
            return original_terminal(
                controller,witness=witness,observed_at_s=observed_at_s,
                session_file=self.session_file)
        with patch(
                "application.main_post_off_rest_receipt."
                "persist_normal_terminal_off_observation",
                side_effect=exact_existing_cas):
            finished=await self.finish_tick(422.,output=False)
        self.assertNotIn("RESEARCH_STOP",finished.get("log_event",""))
        self.assertEqual([x[0] for x in self.edge],["arm","clear"])
        self.assertIsInstance(host._research_finish_completion,ResearchFinishResult)
        self.assertEqual(len({
            host._research_finish_completion.main_off_witness,
            host._research_finish_completion.endpoint_off_witness,
            host._research_finish_completion.terminal_off_witness,
        }),3)
        self.assertEqual(host.current_stage,host.STAGE_DONE)
        # Done is not yet a D18 result until canonical terminal CAS readback.
        transition=await self.finish_tick(425.,output=False)
        self.assertIn("native_main -> reviewed_finish",
                      transition.get("log_event",""))
        self.assertEqual(host._research_sequence_cursor.position,2)
        finish_review=await self.finish_tick(430.,output=False)
        self.assertIn("reviewed_finish -> rest",
                      finish_review.get("log_event",""))
        return host

    async def test_v1_pinned_model_finish_preflight_and_original_main_handoff(self):
        version=self.pending.research_program_version
        host=await self.complete_original_finish()
        await self.finish_tick(435.,output=False)
        await self.finish_tick(440.,output=False)
        final=await self.finish_tick(445.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",final.get("log_event",""))
        self.assertEqual([x[0] for x in self.app.execution_port.physical],
                         ["enable","off","enable","off","off"])
        document=inspect_existing_research_session(
            path=self.session_file,kind="composite",
            session_id=host._research_session_id,
            program=self.research.load("nir_model_finish",version))
        self.assertEqual(document["status"],"RECIPE_SEQUENCE_FINISHED")
        reviewed=next(e for e in document["events"]
                      if e["stage"]=="reviewed_finish")
        self.assertEqual(reviewed["outcome"],"COMPLETED")
        evidence=reviewed["observed"]["model_finish"]
        self.assertTrue(evidence["watchdog_clear_confirmed"])
        self.assertEqual(evidence["method_reference"],
                         self.reviewed.evidence_reference)
        self.assertEqual(evidence["terminal_off_witness"],
                         host._research_finish_completion.terminal_off_witness)

    async def test_v2_same_original_owner_no_new_code_or_second_START(self):
        self.pending.research_program_version=2
        await self.test_v1_pinned_model_finish_preflight_and_original_main_handoff()

    async def test_superseded_model_version_blocks_START_before_any_ON(self):
        changed=replace(self.reviewed,program=replace(
            finish_method(),endpoint_current_upper_a=.2))
        await record_service_review(
            "efb-70",intent=ChargeIntent.NORMAL,recipe_scope="default",
            reviewed_at=975.,evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=None,
                manufacturer_finish_review=changed))
        blocked=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertFalse(blocked.started)
        self.assertIn("pinned model FINISH",blocked.reason)
        self.assertEqual(self.app.execution_port.physical,[])
        self.assertFalse(self.session_file.exists())

    async def test_uncertain_watchdog_ARM_never_triggers_second_ON(self):
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.finish_tick(100.,output=False)
        await self.finish_tick(101.,output=False)
        self.assertEqual([x[0] for x in
                          self.app.execution_port.physical],["enable"])
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+105.,
            voltage=14.,current=.2,ah=.1))
        off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=off.native_off_witness_reference,
            observed_at_s=self.wall_base+106.)
        uncertain=AsyncMock(return_value=None)
        self.app.execution_port.execute_model_finish_watchdog_action=uncertain
        denied=await self.finish_tick(110.,output=False)
        self.assertIn("RESEARCH_STOP",denied["log_event"])
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(uncertain.await_count,1)
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical].count("enable"),1)
        await self.finish_tick(120.,output=False)
        self.assertEqual(uncertain.await_count,1)
        self.assertIsNone(host._research_finish_completion)

    async def test_missing_physical_edge_refuses_whole_START(self):
        self.app.execution_port.review_model_finish_physical_envelope=AsyncMock(
            return_value=None)
        result=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertFalse(result.started)
        self.assertIn("edge/watchdog/source",result.reason)
        self.assertEqual(self.app.execution_port.physical,[])
        self.assertFalse(self.session_file.exists())

    async def test_finish_is_not_a_second_energizing_stage(self):
        doc=composed_finish(3)
        doc["stages"][1]["transitions"]=[{"to":"rest"}]
        with self.assertRaises(ValueError):
            self.research.save(doc)
        doc=composed_finish(3)
        doc["stages"][2]["max_visits"]=2
        # Publish schema may accept it; source-only START refuses topology.
        published=self.research.save(doc)
        from application.research_program_start import prepare_research_start
        self.pending.research_program_version=3
        with self.assertRaisesRegex(ValueError,"unique non-repeating"):
            prepare_research_start(self.app,self.pending)

    async def test_model_finish_completion_needs_three_distinct_OFF_and_watchdog(self):
        from application.research_finish_existing_owner import (
            capture_original_finish_completion,
        )
        host=SimpleNamespace(
            _research_model_finish_plan=SimpleNamespace(),
            _model_finish_bound_plan=SimpleNamespace(),
        )
        self.assertFalse(capture_original_finish_completion(
            host,SimpleNamespace(),watchdog_cleared=False))

if __name__=="__main__":
    import unittest
    unittest.main()
