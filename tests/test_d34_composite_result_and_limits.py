"""D34 positive local limits and existing D18 sequence result projection."""
import unittest

from runtime.charge.analytics.research_stage_limits import (
    inspect_stage_measurement_limits,
)
from runtime.charge.programs.research_program_routing import route_reviewed_stage
from application.research_program_readback import project_research_result
from runtime.discharge.sequence import inspect_sequence
from tests.test_d34_composite_sequence_cursor import ResearchD18CursorTests
from tests.test_d34_composite_research import spec


def native(amps, now=100):
    return {"source":"native_rd","quality":"qualified",
            "source_reference":"esp_native_generation:2",
            "timestamp_s":now,"values":{"current_a":amps,
                                        "voltage_v":14.4,
                                        "temperature_c":25.}}


class CompositeLocalResultTests(unittest.TestCase):
    def test_explicit_current_limit_and_quality_requirements(self):
        stage=spec()["stages"][1]
        ok=inspect_stage_measurement_limits(
            stage,[native(1.5)],now_s=100)
        self.assertEqual(ok.status,"WITHIN")
        self.assertEqual(ok.values[0]["measured"],1.5)
        self.assertEqual(inspect_stage_measurement_limits(
            stage,[],now_s=100).status,"UNKNOWN")
        self.assertEqual(inspect_stage_measurement_limits(
            stage,[native(1.5,now=70)],now_s=100).status,"UNKNOWN")
        exceeded=inspect_stage_measurement_limits(
            stage,[native(2.5)],now_s=100)
        self.assertEqual(exceeded.status,"LIMIT_STOP")

        context={"current_stage":"charge","outcome":"COMPLETED",
                 "visits":{"diagnose":1,"charge":1},
                 "stage_results":{"charge":"COMPLETED"},
                 "now_s":100,"stage_elapsed_s":10,"program_elapsed_s":20}
        plan=spec()
        self.assertEqual(route_reviewed_stage(
            plan,samples=[native(2.5)],**context).status,"LIMIT_STOP")
        self.assertEqual(route_reviewed_stage(
            plan,samples=[],**context).status,"WAIT_DATA")
        self.assertEqual(route_reviewed_stage(
            plan,samples=[native(1.5)],**context).next_stage,"rest")

    def test_observation_window_brackets_irregular_native_samples_and_epoch(self):
        from runtime.charge.analytics.research_conditions import (
            evaluate_condition,
        )
        rule={"field":"current_a","source":"native_rd","op":"lte",
              "value":1.0,"hold_s":10,"max_gap_s":5}
        samples=[native(.9,99),native(.85,104),native(.8,109)]
        self.assertTrue(evaluate_condition(
            rule,samples=samples,now_s=110,stage_results={}).matched)
        changed={**samples[-1],"source_reference":"esp_native_generation:3"}
        self.assertIsNone(evaluate_condition(
            rule,samples=[*samples[:-1],changed],now_s=110,
            stage_results={}).matched)
        self.assertIsNone(evaluate_condition(
            rule,samples=[native(.9,104),native(.8,109)],now_s=110,
            stage_results={}).matched)

    def test_existing_d18_cursor_projects_actual_channels_without_new_store(self):
        fixture=ResearchD18CursorTests(methodName="test_missing_exact_D18_reviewed_profile_is_not_executable")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        cursor=fixture.cursor
        decision=inspect_sequence(cursor)
        samples=(native(1.5),{
            "source":"bw600","quality":"qualified",
            "source_reference":"four_wire:qualified",
            "timestamp_s":100,"values":{"discharge_ah":.02,
                                         "discharge_wh":.24}})
        result=project_research_result(
            decision,existing_session_id="original:session:17",
            qualified_samples=samples,now_monotonic=100,max_age_s=5,
            source_history_refs=("D18:trace:17","RD:history:17"))
        self.assertEqual(result["program_id"],"nir_coupled_test")
        self.assertEqual(result["session_id"],"original:session:17")
        self.assertEqual(result["program_version"],1)
        self.assertEqual(
            result["actual_measurements_by_source"]["native_rd"]["values"]["current_a"],1.5)
        self.assertEqual(
            result["actual_measurements_by_source"]["bw600"]["values"]["discharge_ah"],.02)
        self.assertFalse(result["physical_output_off_confirmed_by_owner"])
        self.assertFalse(result["chemical_goal_qualified"])
        stale=project_research_result(
            decision,existing_session_id="original:session:17",
            qualified_samples=samples,now_monotonic=110,max_age_s=5)
        self.assertEqual(stale["actual_measurements_by_source"],{})


if __name__=="__main__":
    unittest.main()
