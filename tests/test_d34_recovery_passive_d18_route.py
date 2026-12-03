from __future__ import annotations

from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from copy import deepcopy

from tests import test_d34_combined_desulf_mix_owner as original
from tests import test_d34_one_start_original_desulf_budget as desulf
from pb_domain import ChargeIntent
from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from runtime.charge.programs.research_program_schema import validate_research_program
from application.research_combined_recovery import (
    reviewed_desulf_mix_program,positive_desulf_before_native,
    combined_scope_in_document,
)
from tests.test_start_transaction_service import FakeMessage
from application.start_transaction_service import start_profile_transactional_result
from application.mix_objective_binding import read_bound_mix_objective


class RoutedSpecialistRecovery(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await original.CombinedOriginalRecovery.asyncSetUp(self)
        self.document=original.combined_program(2)
        self.document["stages"].insert(2,{
            "id":"passive_off_interval",
            "operation":"rest",
            "working_s":3.,
            "limits":{"max_s":30.},
        })
        self.research.save(self.document)
        self.pending.research_program_version=2

    async def asyncTearDown(self):
        await original.CombinedOriginalRecovery.asyncTearDown(self)

    def prepare_original_budget(self,**kwargs):
        return desulf.OriginalDesulfOneStart.prepare_original_budget(self,**kwargs)

    def _elapsed(self,value=None):
        return desulf.OriginalDesulfOneStart._elapsed(self,value)

    def _bounds_for(self,pending):
        return desulf.OriginalDesulfOneStart._bounds_for(self,pending)

    def _monitor(self):
        return desulf.OriginalDesulfOneStart._monitor(self)

    def _observed_off(self,receipt):
        return desulf.OriginalDesulfOneStart._observed_off(self,receipt)

    async def tick(self,*args,**kwargs):
        return await original.CombinedOriginalRecovery.tick(self,*args,**kwargs)

    async def original_mix_terminal(self):
        return await original.CombinedOriginalRecovery.original_mix_terminal(self)

    async def through_desulf_and_native(self):
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.tick(100.,output=False)
        await self.tick(101.,output=False)
        await self.tick(104.,output=True,current=.5)
        await self.tick(105.,output=False)
        completed=await self.tick(106.,output=False)
        self.assertIn("reviewed_desulf -> passive_off_interval",
                      completed.get("log_event",""))
        self.assertEqual(host._research_sequence_cursor.position,2)
        self.assertNotIn("RESEARCH_STOP",
                         (await self.tick(107.,output=False)).get("log_event",""))
        moved=await self.tick(110.,output=False)
        expected=("decision_gate" if self.pending.research_program_version==3
                  else "native_main")
        self.assertIn("passive_off_interval -> "+expected,moved.get("log_event",""))
        current_native_at=111.
        if expected=="decision_gate":
            first_gate=await self.tick(111.,output=False)
            self.assertNotIn("RESEARCH_STOP",first_gate.get("log_event",""))
            decided=await self.tick(112.,output=False)
            self.assertIn("decision_gate -> native_main",
                          decided.get("log_event",""))
            current_native_at=113.
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","reviewed_desulf","passive_off_interval"]+
            (["decision_gate"] if expected=="decision_gate" else []))
        self.assertEqual(history[-1]["outcome"],"COMPLETED")
        evidence=history[-1]["observed"]["last_qualified_measurement"]
        self.assertEqual(evidence["source"],"native_rd")
        self.assertEqual(evidence["quality"],"qualified")
        self.assertEqual(evidence["values"]["output_on"],0.)
        published=self.research.load(
            "nir_desulf_mix_one_start",self.pending.research_program_version)
        self.assertIsNotNone(reviewed_desulf_mix_program(published))
        self.assertTrue(positive_desulf_before_native(
            published,history,current_stage="native_main"))
        started=await self.tick(current_native_at,output=False)
        self.assertNotIn("RESEARCH_STOP",started.get("log_event",""))
        self.assertEqual(host._research_native_stage_binding.stage_id,"native_main")
        self.assertEqual(await read_bound_mix_objective(host),self.objective)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),2)
        return host

    async def test_real_original_passive_stage_between_two_budgeted_owners(self):
        host,when=await self.original_mix_terminal()
        for stamp in (when+5.,when+6.,when+11.,when+16.,when+21.):
            outcome=await self.tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.position==len(
                    host._research_sequence_cursor.plan.steps):
                break
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","reviewed_desulf","passive_off_interval",
            "native_main","reviewed_mix","rest","disposition"])
        self.assertFalse(history[-1]["observed"][
            "service_disposition"]["chemical_restoration_proven"])
        self.assertEqual(history[-1]["observed"][
            "service_disposition"]["original_verified_treatment_visits"],2)

    async def test_d18_conditionally_routes_passive_analysis_to_reviewed_mix(self):
        doc=original.combined_program(3)
        doc["stages"].insert(2,{
            "id":"passive_off_interval","operation":"rest",
            "working_s":3.,"limits":{"max_s":30.},
        })
        doc["stages"].insert(3,{
            "id":"decision_gate","operation":"analysis",
            "working_s":1.,"limits":{"max_s":30.},
            "transitions":[
                {"to":"native_main",
                 "when":{"stage":"reviewed_desulf","status":"COMPLETED"}},
                {"to":"disposition"}],
        })
        self.research.save(doc)
        self.pending.research_program_version=3
        host,when=await self.original_mix_terminal()
        history=host._research_sequence_cursor.research_stage_history
        decision=next(x for x in history if x["stage"]=="decision_gate")
        self.assertEqual(decision["outcome"],"COMPLETED")
        self.assertEqual(decision["next_stage"],"native_main")
        self.assertEqual(decision["condition_evaluations"][0]["status"],"MATCH")
        for t in (when+5.,when+6.,when+11.,when+16.,when+21.):
            outcome=await self.tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.position==len(
                    host._research_sequence_cursor.plan.steps):
                break
        self.assertEqual([x["stage"] for x in
                          host._research_sequence_cursor.research_stage_history],[
            "diagnose","reviewed_desulf","passive_off_interval",
            "decision_gate","native_main","reviewed_mix","rest","disposition"])
        self.assertFalse(host._research_sequence_cursor.halted)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),2)

    async def test_d18_reviewed_fallback_skips_native_mix_without_second_power(self):
        # The original D18 condition is false because REST had outcome
        # COMPLETED, not GOAL_REACHED. This tests reviewed routing without
        # inventing a chemical or voltage threshold for battery treatment.
        doc=original.combined_program(3)
        doc["stages"].insert(2,{
            "id":"passive_off_interval","operation":"rest",
            "working_s":3.,"limits":{"max_s":30.},
        })
        doc["stages"].insert(3,{
            "id":"decision_gate","operation":"analysis",
            "working_s":1.,"limits":{"max_s":30.},
            "transitions":[
                {"to":"native_main",
                 "when":{"stage":"passive_off_interval",
                         "status":"GOAL_REACHED"}},
                {"to":"disposition"}],
        })
        self.research.save(doc)
        self.pending.research_program_version=3
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        for t,output,current in (
                (100.,False,0.),(101.,False,0.),(104.,True,.5),
                (105.,False,0.),(106.,False,0.),
                (107.,False,0.),(110.,False,0.),
                (111.,False,0.)):
            reply=await self.tick(t,output=output,current=current)
            self.assertNotIn("RESEARCH_STOP",reply.get("log_event",""))
        decided=await self.tick(112.,output=False)
        self.assertIn("decision_gate -> disposition",
                      decided.get("log_event",""))
        self.assertEqual(host._research_sequence_cursor.position,7)
        self.assertIsNone(host._research_native_stage_binding)
        self.assertEqual(sum(x[0]=="enable" for x in
                             self.app.execution_port.physical),1)
        finished=await self.tick(113.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",finished.get("log_event",""))
        events=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in events],[
            "diagnose","reviewed_desulf","passive_off_interval",
            "decision_gate","disposition"])
        gate=events[-2]
        self.assertEqual(gate["condition_evaluations"][0]["status"],"NO_MATCH")
        self.assertEqual(events[-1]["observed"][
            "service_disposition"]["original_verified_treatment_visits"],1)
        self.assertFalse(events[-1]["observed"][
            "service_disposition"]["may_start_next_charge"])

    async def test_passive_checkpoint_missing_evidence_cannot_reauthorize_native(self):
        host=await self.through_desulf_and_native()
        from runtime.charge.persistence import read_canonical_session
        raw=read_canonical_session(self.session_file)
        review=host._service_review_binding
        native=raw["native_recipe_selection_v1"]
        self.assertTrue(combined_scope_in_document(raw,review,native))
        for mode in ("missing_result","unqualified_native","skip_interval",
                     "foreign_stage","wrong_route","skipped_visit"):
            damaged=deepcopy(raw)
            history=damaged["research_composite_session_v1"]["stage_results"]
            if mode=="missing_result":
                history[-1]["outcome"]="REVIEW_REQUIRED"
            elif mode=="unqualified_native":
                history[-1]["observed"]["last_qualified_measurement"]["quality"]="unqualified"
            elif mode=="skip_interval":
                history.pop()
            elif mode=="foreign_stage":
                history[-1]["stage"]="invalid_stage"
            elif mode=="wrong_route":
                history[-1]["next_stage"]="disposition"
            else:
                history[-1]["visit"]=2
                history[-1]["observed"]["last_qualified_measurement"]["visit"]=2
            with self.subTest(mode=mode):
                self.assertFalse(combined_scope_in_document(
                    damaged,review,native))


if __name__=="__main__":
    import unittest
    unittest.main()
