"""Positive NIR CV/decay active endpoint and limits from EXISTING Native reports."""
from __future__ import annotations

import unittest

from application.research_program_observation import rd_native_observation
from runtime.charge.analytics.research_conditions import evaluate_condition
from runtime.charge.analytics.research_active_stage import inspect_active_stage
from runtime.charge.programs.research_program_schema import validate_research_program
from runtime.charge.programs.research_program_routing import route_reviewed_stage
from tests.test_d08_main_native_evidence import live
from tests.test_d08_exposure_trace import add_exposure_fields


SCOPE={"session":"research:one","stage":"charge","visit":1}


def rd_sample(t,i,*,mode=0,generation=5,visit=1):
    report=live(t,current=i,mode=mode,generation=generation)
    add_exposure_fields(report,power=14.7*i)
    report["switch"]="on"
    return rd_native_observation(report,now_monotonic=t+1,
                                 session_id="research:one",
                                 stage_id="charge",visit=visit)


def goal():
    return {"all":[
        {"field":"is_cv","source":"native_rd","op":"gte","value":.5,
         "hold_s":10,"max_gap_s":5},
        {"field":"current_a","source":"native_rd","op":"lte","value":1.1,
         "hold_s":10,"max_gap_s":5},
        {"field":"current_a","source":"native_rd","op":"regression_lte",
         "value":-.015,"rate_unit":"per_s","window_s":10,
         "max_gap_s":5},
    ]}


def stage():
    return {"id":"charge","operation":"step",
            "recipe":{"name":"nir_charge","version":1},
            "limits":{"max_s":60,"current_a":2,
                      "max_sample_gap_s":5},
            "completion":{"goal":goal(),"no_effect_after_s":25}}


class ActiveNirCVTests(unittest.TestCase):
    def test_native_full_source_separates_battery_output_setpoints_mode_and_protection(self):
        report=live(100,current=.9,mode=0,generation=5)
        add_exposure_fields(report,power=13.2)
        report["voltage"]=14.55
        report["switch"]="on"
        qualified=rd_native_observation(report,now_monotonic=101,
                          session_id="research:one",stage_id="charge",visit=1)
        self.assertEqual(qualified["values"]["battery_voltage_v"],14.7)
        self.assertEqual(qualified["values"]["output_voltage_v"],14.55)
        self.assertEqual(qualified["values"]["set_voltage_v"],14.7)
        self.assertEqual(qualified["values"]["set_current_a"],1.2)
        self.assertEqual(qualified["values"]["is_cv"],1.)
        self.assertEqual(qualified["values"]["is_cc"],0.)
        self.assertEqual(qualified["values"]["output_on"],1.)
        self.assertEqual(qualified["values"]["protection_code"],0)
        self.assertNotIn("charge_ah",qualified["values"])
        self.assertNotIn("charge_wh",qualified["values"])
        report["_meta"]["set_current_readback_v2"]["source"]="ha_cache"
        unqualified=rd_native_observation(report,now_monotonic=101,
                          session_id="research:one",stage_id="charge",visit=1)
        self.assertNotIn("is_cv",unqualified["values"])
        self.assertNotIn("set_current_a",unqualified["values"])

    def test_active_condition_works_during_charge_not_only_after_timed_endpoint(self):
        s=[rd_sample(t,i) for t,i in ((100,1.),(105,.9),(110,.8))]
        self.assertTrue(all(x is not None and x["values"]["is_cv"]==1 for x in s))
        self.assertTrue(evaluate_condition(goal(),samples=s,now_s=110,
                          stage_results={},scope=SCOPE).matched)
        decision=inspect_active_stage(stage(),program_max_s=100,
                   samples=s,now_s=110,stage_elapsed_s=10,
                   program_elapsed_s=10,stage_results={},scope=SCOPE)
        self.assertEqual(decision.status,"GOAL_REACHED")
        self.assertTrue(decision.request_existing_owner_off)
        self.assertFalse(decision.may_actuate)
        mismatch=inspect_active_stage(stage(),program_max_s=100,
                   samples=[*s[:2],rd_sample(110,.8,mode=1)],
                   now_s=110,stage_elapsed_s=10,
                   program_elapsed_s=10,stage_results={},scope=SCOPE)
        self.assertEqual(mismatch.status,"RUNNING")
        invalid=inspect_active_stage(stage(),program_max_s=100,
                   samples=[rd_sample(105,.9,visit=2)],
                   now_s=110,stage_elapsed_s=10,
                   program_elapsed_s=10,stage_results={},scope=SCOPE)
        self.assertEqual(invalid.status,"DATA_INVALID")
        self.assertTrue(invalid.request_existing_owner_off)

    def test_regression_and_secant_have_explicit_units_and_stage_epoch(self):
        sample_series=[rd_sample(t,i) for t,i in ((100,1.),(105,.9),(110,.8))]
        reg={"field":"current_a","source":"native_rd","op":"regression_lte",
             "value":-.015,"rate_unit":"per_s","window_s":10,
             "max_gap_s":5}
        result=evaluate_condition(reg,samples=sample_series,now_s=110,
                                  stage_results={},scope=SCOPE)
        self.assertAlmostEqual(result.observed,-.02)
        hourly={**reg,"rate_unit":"per_h","value":-70}
        self.assertTrue(evaluate_condition(
            hourly,samples=sample_series,now_s=110,
            stage_results={},scope=SCOPE).matched)
        mixed=[*sample_series[:2],rd_sample(110,.8,generation=6)]
        self.assertIsNone(evaluate_condition(
            reg,samples=mixed,now_s=110,stage_results={},scope=SCOPE).matched)
        next_visit=[*sample_series[:2],rd_sample(110,.8,visit=2)]
        self.assertIsNone(evaluate_condition(
            reg,samples=next_visit,now_s=111,stage_results={},
            scope=SCOPE).matched)

    def test_active_limit_no_effect_dose_and_rest(self):
        s=[rd_sample(100,1.,mode=1)]
        limit=inspect_active_stage(stage(),program_max_s=100,
                   samples=[rd_sample(100,3.)],now_s=100,
                   stage_elapsed_s=1,program_elapsed_s=1,
                   stage_results={},scope=SCOPE)
        self.assertEqual(limit.status,"LIMIT")
        self.assertTrue(limit.request_existing_owner_off)
        no_effect=inspect_active_stage(stage(),program_max_s=100,
                   samples=s,now_s=100,stage_elapsed_s=26,
                   program_elapsed_s=26,stage_results={},scope=SCOPE)
        self.assertEqual(no_effect.status,"DATA_INVALID")
        # A complete, observed, but non-matching hold is a scientific
        # NO_EFFECT, not an accident or a full charge claim.
        s=[rd_sample(t,1.5,mode=1) for t in (100,105,110)]
        noneffect=inspect_active_stage(stage(),program_max_s=100,
                   samples=s,now_s=110,stage_elapsed_s=26,
                   program_elapsed_s=26,stage_results={},scope=SCOPE)
        self.assertEqual(noneffect.status,"NO_EFFECT")
        self.assertTrue(noneffect.request_existing_owner_off)
        dose_stage={**stage(),"completion":{"dose":{
            "field":"charge_ah","gte":.1}}}
        measured=[{**rd_sample(110,1.),"values":{**rd_sample(110,1.)["values"],
                   "charge_ah":.15}}]
        planned=inspect_active_stage(dose_stage,program_max_s=100,
                    samples=measured,now_s=110,stage_elapsed_s=10,
                    program_elapsed_s=10,stage_results={},scope=SCOPE)
        self.assertEqual(planned.status,"PLANNED_DOSE")
        self.assertTrue(planned.request_existing_owner_off)
        rest={"id":"rest","operation":"rest","limits":{"max_s":30},
              "completion":{"goal":{"field":"battery_voltage_v","source":"native_rd",
              "op":"gte","value":12.5,"max_gap_s":5}}}
        self.assertEqual(inspect_active_stage(rest,program_max_s=100,
             samples=[],now_s=110,stage_elapsed_s=29,
             program_elapsed_s=29,stage_results={},scope=SCOPE).status,"AWAIT_DATA")
        self.assertEqual(inspect_active_stage(rest,program_max_s=100,
             samples=[],now_s=110,stage_elapsed_s=30,
             program_elapsed_s=30,stage_results={},scope=SCOPE).status,"LIMIT")

    def test_active_completion_schema_does_not_change_old_recipe_contract(self):
        doc={"id":"simple","version":1,"battery_id":"test:1",
             "purpose":"research","limits":{"max_total_s":100,"max_transitions":10},
             "stages":[
                 {"id":"diagnose","operation":"diagnostics","limits":{"max_s":5}},
                 {**stage(),"transitions":[]},
             ]}
        self.assertEqual(validate_research_program(doc)["stages"][1]["completion"]["goal"],
                         goal())
        malformed={**doc,"stages":[doc["stages"][0],{**stage(),
              "completion":{"no_effect_after_s":10},"transitions":[]}]}
        with self.assertRaises(ValueError):
            validate_research_program(malformed)

    def test_expected_no_effect_route_is_not_safety_stop(self):
        doc={"id":"alternate","version":1,"battery_id":"test:1",
             "purpose":"research","limits":{"max_total_s":100,"max_transitions":10},
             "stages":[
                 {"id":"diagnose","operation":"diagnostics","limits":{"max_s":5}},
                 {**stage(),"transitions":[
                    {"to":"repair","when":{"stage":"charge","status":"NO_EFFECT"}},
                    {"to":"finish"}]},
                 {"id":"repair","operation":"analysis","limits":{"max_s":5},
                  "transitions":[{"to":"finish"}]},
                 {"id":"finish","operation":"native","recipe":{"name":"nir_native","version":1},
                  "limits":{"max_s":50}},
             ]}
        result=route_reviewed_stage(doc,current_stage="charge",outcome="NO_EFFECT",
               visits={"diagnose":1,"charge":1},
               stage_results={"charge":"NO_EFFECT"},
               samples=[rd_sample(110,1.)],now_s=110,
               stage_elapsed_s=20,program_elapsed_s=30)
        self.assertEqual(result.status,"NEXT_REVIEWED_STAGE")
        self.assertEqual(result.next_stage,"repair")


if __name__=="__main__":
    unittest.main()
