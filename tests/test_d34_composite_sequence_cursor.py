"""The EXISTING D18 SequenceCursor owns branched D34 step order.

Original reviewed charge/load decisions are supplied by their existing owners;
all hardware flags in this test are synthetic, not BW A1–A7 acceptance.
"""
from __future__ import annotations

from dataclasses import replace
import tempfile
from pathlib import Path
import unittest

from runtime.charge.programs.recipe_library import RecipeLibrary
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.research_program_schema import pin_program_dependencies
from tests.test_d34_composite_research import spec
from application.research_program_sequence import bind_research_sequence
from runtime.discharge.program import DischargeProgram
from runtime.discharge.sequence import (
    SequenceCursor,SequenceStatus,complete_reviewed_step,
)
from runtime.discharge.stop_policy import Result,Reason
from tests.test_d18_discharge_offline import program, begin, sample
from runtime.discharge.offline_monitor import observe_discharge


class ResearchD18CursorTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)/"user_recipes"
        root.mkdir()
        self.steps=RecipeLibrary(root,max_voltage_v=15.5,max_current_a=7.2)
        self.native=NativeRecipeDraftLibrary(root.parent/"native_recipe_drafts")
        self.steps.save({"id":"nir_charge","version":1,"steps":[
            {"action":"set","params":{"voltage_v":14.4,"current_a":1.5},
             "until":{"after_seconds":3}},
            {"action":"off","params":{},"until":{"after_seconds":1}}]})
        self.native.save("nir_native",1,
                         {"schema":1,"base_recipe_id":"native_efb_normal",
                          "execution_kind":"native_authority","overrides":{}})
        self.program=pin_program_dependencies(spec(),self.steps,self.native)
        self.reviewed=replace(program(DischargeProgram.PARTIAL),
                              battery_id="synthetic:lab",
                              method_reference="D18:test-review")
        self.plan=bind_research_sequence(
            self.program,reviewed_discharge_profiles={
                "D18:test-review":self.reviewed})
        self.cursor=SequenceCursor(self.plan)
        self.samples=(
            {"source":"bw600","quality":"qualified","timestamp_s":100,
             "values":{"discharge_ah":2.}},
            {"source":"native_rd","quality":"qualified","timestamp_s":100,
             "values":{"temperature_c":25.,"current_a":1.5}})
        self.stage_results={}

    def advance(self,*,samples=None,**facts):
        current=self.plan.steps[self.cursor.position]
        flags={
            "step_reference":current.reference,
            "independent_rd_off":True,"independent_bw_off":True,
            "physical_load_off":True,"exposure_bounded_until_off":True,
            "independent_review_accepted":True,
            "research_samples":self.samples if samples is None else samples,
            "research_stage_results":self.stage_results,
            "research_now_s":100.,
            "research_stage_elapsed_s":1.,
            "research_program_elapsed_s":100.,
        }
        flags.update(facts)
        decision=complete_reviewed_step(self.cursor,**flags)
        if decision.status in (SequenceStatus.NEXT_STEP_REVIEW,SequenceStatus.FINISHED):
            self.stage_results[current.reference]="COMPLETED"
            self.cursor=decision.cursor
        return decision

    def discharge_tick(self,session_id):
        attempt=replace(begin(self.reviewed),session_id=session_id)
        for t,voltage in ((0,12.6),(10,12.),(20,11.0)):
            tick=observe_discharge(attempt,sample(t,voltage,3.))
            attempt=tick.attempt
        self.assertIs(tick.decision.reason,Reason.COMPLETE)
        self.assertTrue(tick.decision.request_off)
        return tick

    def test_existing_d18_cursor_branches_and_repeats_until_final_off(self):
        self.assertEqual(self.advance(diagnostics_accepted=True,
             diagnostic_decision_reference="diagnosed:synthetic").next_reference,
             "charge")
        self.advance(charge_method_completed=True)
        self.advance(rest_comparable=True)
        tick=self.discharge_tick("offline:attempt1")
        self.advance(discharge_tick=tick,discharge_decision=tick.decision,
                     discharge_result=Result.PARTIAL)
        self.assertEqual(self.plan.steps[self.cursor.position].reference,"evaluate")
        reviewed=self.advance()
        self.assertEqual(reviewed.next_reference,"charge")
        metadata=reviewed.metadata()
        self.assertEqual(metadata["program_id"],"nir_coupled_test")
        self.assertEqual(metadata["program_version"],1)
        self.assertEqual(metadata["stage_visits"]["load"],1)
        self.assertEqual(metadata["condition_evaluations"][0]["status"],"MATCH")
        self.assertFalse(metadata["may_actuate"])
        self.assertEqual(self.cursor.completed,
                         ("diagnose","charge","rest","load","evaluate"))
        self.advance(charge_method_completed=True)
        self.advance(rest_comparable=True)
        tick2=self.discharge_tick("offline:attempt2")
        self.advance(discharge_tick=tick2,discharge_decision=tick2.decision,
                     discharge_result=Result.PARTIAL)
        changed=(self.samples[0],{**self.samples[1],
                                  "values":{"temperature_c":35.}})
        self.assertEqual(self.advance(samples=changed).next_reference,"finish")
        terminal=self.advance(charge_method_completed=True)
        self.assertIs(terminal.status,SequenceStatus.FINISHED)
        self.assertEqual(self.cursor.completed.count("charge"),2)
        self.assertEqual(self.cursor.completed.count("load"),2)
        self.assertEqual(self.cursor.completed_discharge_sessions,
                         ("offline:attempt1","offline:attempt2"))

    def test_unknown_analytics_does_not_skip_or_rearm(self):
        self.advance(diagnostics_accepted=True,
                     diagnostic_decision_reference="diagnosed:synthetic")
        self.advance(charge_method_completed=True)
        self.advance(rest_comparable=True)
        tick=self.discharge_tick("offline:attempt1")
        self.advance(discharge_tick=tick,discharge_decision=tick.decision,
                     discharge_result=Result.PARTIAL)
        previous=self.cursor
        result=self.advance(samples=())
        self.assertIs(result.status,SequenceStatus.AWAIT_CONDITION)
        self.assertEqual(result.cursor,previous)
        self.assertEqual(result.next_reference,"evaluate")
        self.assertFalse(result.may_actuate)

    def test_missing_exact_D18_reviewed_profile_is_not_executable(self):
        with self.assertRaises(ValueError):
            bind_research_sequence(self.program,reviewed_discharge_profiles={})


if __name__=="__main__":
    unittest.main()
