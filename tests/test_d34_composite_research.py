"""D34 composite NIR program: existing canonical libraries, local conditions,
bounded route selection and existing physical owners in isolated virtual form.

Does NOT claim automatic live composite START or BW600 A1–A7 acceptance.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from runtime.charge.analytics.research_conditions import (
    evaluate_condition,validate_condition,
)
from runtime.charge.programs.research_program_routing import route_reviewed_stage
from runtime.charge.programs.recipe_schema import parse_recipe
from tests.test_user_recipe_full_cycle import FakePort
from application.recipe_existing_session import advance_in_existing_session
from application.recipe_session_lifecycle import RecipeSession
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.execution_intent.models import SafetyContext
from types import SimpleNamespace
from runtime.discharge.stop_policy import Reason
from runtime.discharge.offline_monitor import observe_discharge
from tests.test_d18_discharge_offline import begin, sample, program as discharge_program

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/"tools"/"research_recipe_exchange.py"


def spec(version=1):
    return {"id":"nir_coupled_test","version":version,"battery_id":"synthetic:lab",
            "purpose":"research","limits":{"max_total_s":2000,"max_transitions":24},
            "stages":[
        {"id":"diagnose","operation":"diagnostics","limits":{"max_s":60}},
        {"id":"charge","operation":"step","recipe":{"name":"nir_charge","version":1},
         "limits":{"max_s":100,"current_a":2.,"max_sample_gap_s":10.},"max_visits":2},
        {"id":"rest","operation":"rest","limits":{"max_s":300},
         "max_visits":2},
        {"id":"load","operation":"bw_discharge","method_reference":"D18:test-review",
         "limits":{"max_s":200,"discharge_ah":3,"max_sample_gap_s":10.},"max_visits":2},
        {"id":"evaluate","operation":"analysis","limits":{"max_s":30},
         "max_visits":2,
         "transitions":[
            {"to":"charge","when":{"all":[
                {"field":"discharge_ah","source":"bw600","op":"gte",
                 "value":1.5,"max_gap_s":10},
                {"field":"temperature_c","source":"native_rd","op":"lte",
                 "value":30,"max_gap_s":10}
            ]}},
            {"to":"finish"}]},
        {"id":"finish","operation":"native","recipe":{"name":"nir_native","version":1},
         "limits":{"max_s":600}}]}


class CompositeResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.library=Path(self.temp.name)/"user_recipes"
        self.library.mkdir()

    def cli(self,action,*flags,body=None,ok=True):
        cmd=[sys.executable,str(CLI),action,"--library-root",str(self.library),*flags]
        process=subprocess.run(cmd,input=body,text=True,capture_output=True,cwd=ROOT)
        self.assertEqual(process.returncode,0 if ok else 2,process.stderr)
        return json.loads(process.stdout if ok else process.stderr)

    def dependencies(self):
        charge={"id":"nir_charge","version":1,"steps":[
            {"action":"set","params":{"voltage_v":14.4,"current_a":1.5},
             "until":{"after_seconds":3}},
            {"action":"off","params":{},"until":{"after_seconds":1}}]}
        native={"name":"nir_native","version":1,
                "draft":{"schema":1,"base_recipe_id":"native_efb_normal",
                         "execution_kind":"native_authority","overrides":{}}}
        for kind,body in (("step",charge),("native",native)):
            result=self.cli("publish","--stdin","--kind",kind,
                            "--expected-previous","0",body=json.dumps(body))
            self.assertEqual(result["status"],"PUBLISHED")

    def test_composite_v1_v2_publish_and_owner_execution_with_bounded_repeat(self):
        self.dependencies()
        results=[]
        for version in (1,2):
            source=spec(version)
            # Program revision is independent of the pinned step recipe.
            if version==2:
                source["stages"][4]["transitions"][0]["when"]["all"][0]["value"]=1.7
            body=json.dumps(source)
            validated=self.cli("validate","--kind","composite","--stdin",body=body)
            self.assertEqual(validated["status"],"VALIDATED")
            saved=self.cli("publish","--kind","composite","--stdin",
                           "--expected-previous",str(version-1),body=body)
            self.assertEqual(saved["status"],"PUBLISHED")
            self.assertIn("charge",saved["bindings"])
            self.assertIn("finish",saved["bindings"])
            self.assertFalse(saved["live_composition_executor_installed"])
            self.assertEqual(self.cli("publish","--kind","composite","--stdin",
                            "--expected-previous",str(version-1),
                            body=body)["status"],"ALREADY_PUBLISHED")
            loaded=self.cli("readback","--kind","composite","--id",
                            "nir_coupled_test","--version",str(version))
            self.assertEqual(loaded["document"]["bindings"],saved["bindings"])
            prepared=self.cli("prepare","--kind","composite","--id",
                              "nir_coupled_test","--version",str(version))
            self.assertEqual(len(prepared["stage_owners"]),6)
            self.assertFalse(prepared["local_hardware_composition_ready"])
            results.append(loaded["document"])
        self.assertNotEqual(results[0]["stages"],results[1]["stages"])

        # Existing step-recipe owner executes the same pinned revision twice.
        from runtime.charge.programs.recipe_library import RecipeLibrary
        recipe=RecipeLibrary(self.library,max_voltage_v=15.5,max_current_a=7.2).load(
            "nir_charge",1)
        async def original_owner_once(index):
            owner=FakePort()
            owner.output=False
            session=RecipeSession(recipe,RecipeExecutionIdentity(
                f"composite_stage_{index}","existing-trace"))
            host=SimpleNamespace(OVP_OFFSET=.1,OCP_OFFSET=.1,
                                 _cap_current=lambda value:value)
            folder=self.library/"_runs"/f"composite_stage_{index}"
            for now in (100.,103.,104.):
                session,receipt=await advance_in_existing_session(
                    session,host=host,port=owner,now_s=now,
                    measurements={"voltage":14.4,"current":.1},
                    safety_context=SafetyContext(),voltage_ceiling_v=15.5,
                    state_path=folder/"runner.json",journal_path=folder/"events.jsonl")
                self.assertTrue(receipt.verified)
            self.assertTrue(session.state.completed)
            self.assertFalse(owner.output)
            return owner.actions
        self.assertEqual(asyncio.run(original_owner_once(1)),
                         asyncio.run(original_owner_once(2)))

        # Existing D18 offline monitor decides BW discharge; not a new driver.
        discharge=discharge_program()
        attempt=begin(discharge)
        tick=None
        for t,voltage in ((0,12.6),(10,12.0),(20,10.8)):
            tick=observe_discharge(attempt,sample(t,voltage,3.))
            attempt=tick.attempt
        self.assertIs(tick.decision.reason,Reason.ENDPOINT)
        self.assertTrue(tick.decision.request_off)

        sampled=[{"source":"bw600","quality":"qualified","timestamp_s":100,
                  "values":{"discharge_ah":2.}},
                 {"source":"native_rd","quality":"qualified","timestamp_s":100,
                  "values":{"temperature_c":25.}}]
        p=results[0]
        first=route_reviewed_stage(p,current_stage="evaluate",outcome="COMPLETED",
              visits={"diagnose":1,"charge":1,"rest":1,"load":1,"evaluate":1},
              stage_results={"load":"COMPLETED"},samples=sampled,now_s=100,
              stage_elapsed_s=1,program_elapsed_s=100)
        self.assertEqual(first.status,"NEXT_REVIEWED_STAGE")
        self.assertEqual(first.next_stage,"charge")
        self.assertEqual(first.conditions[0]["status"],"MATCH")
        missing=route_reviewed_stage(p,current_stage="evaluate",outcome="COMPLETED",
              visits={"diagnose":1,"charge":1,"rest":1,"load":1,"evaluate":1},
              stage_results={"load":"COMPLETED"},samples=[],now_s=100,
              stage_elapsed_s=1,program_elapsed_s=100)
        self.assertEqual(missing.status,"WAIT_DATA")
        self.assertIsNone(missing.next_stage)
        fallback=route_reviewed_stage(p,current_stage="evaluate",outcome="COMPLETED",
              visits={"diagnose":1,"charge":2,"rest":2,"load":2,"evaluate":2},
              stage_results={"load":"COMPLETED"},
              samples=[sampled[0],{**sampled[1],"values":{"temperature_c":35.}}],
              now_s=100,stage_elapsed_s=1,program_elapsed_s=500)
        self.assertEqual(fallback.next_stage,"finish")
        bounded=route_reviewed_stage(p,current_stage="evaluate",outcome="COMPLETED",
              visits={"diagnose":1,"charge":2,"rest":2,"load":2,"evaluate":2},
              stage_results={"load":"COMPLETED"},samples=sampled,now_s=100,
              stage_elapsed_s=1,program_elapsed_s=500)
        self.assertEqual(bounded.status,"LIMIT_STOP")

    def test_compound_hold_trend_and_previous_result_unknown_are_not_true(self):
        samples=[{"source":"native_rd","quality":"qualified","timestamp_s":t,
                  "source_reference":"esp_native_generation:1",
                  "values":{"current_a":i,"temperature_c":25+i/100}}
                 for t,i in ((100,1.),(105,.9),(110,.8))]
        condition={"all":[
            {"field":"current_a","source":"native_rd","op":"lte","value":1.01,
             "hold_s":10,"max_gap_s":5},
            {"any":[{"stage":"main","status":"COMPLETED"},
                    {"field":"current_a","source":"native_rd","op":"slope_lte",
                     "value":-.015,"window_s":10,"max_gap_s":5}]}]}
        result=evaluate_condition(condition,samples=samples,now_s=110,
                                  stage_results={})
        self.assertTrue(result.matched)
        result=evaluate_condition(condition,samples=samples[:1],now_s=110,
                                  stage_results={})
        self.assertIsNone(result.matched)
        with self.assertRaises(ValueError):
            validate_condition({"field":"sg_cell_1","op":"gte","value":1.25})
        with self.assertRaises(ValueError):
            validate_condition({"all":[]})

    def test_versioned_nir_json_examples_match_real_cli(self):
        for kind,name in (("step","d34_nir_step_v1.json"),
                          ("native","d34_nir_native_v1.json")):
            body=(ROOT/"docs"/"examples"/name).read_text(encoding="utf-8")
            self.assertEqual(self.cli(
                "publish","--kind",kind,"--stdin","--expected-previous","0",
                body=body)["status"],"PUBLISHED")
        for version in (1,2):
            body=(ROOT/"docs"/"examples"/f"d34_nir_composite_v{version}.json"
                  ).read_text(encoding="utf-8")
            result=self.cli("publish","--kind","composite","--stdin",
                            "--expected-previous",str(version-1),body=body)
            self.assertEqual(result["status"],"PUBLISHED")
            readback=self.cli("readback","--kind","composite","--id",
                              "nir_coupled_test","--version",str(version))
            self.assertEqual(readback["document"]["version"],version)
            self.assertEqual(readback["document"]["bindings"],result["bindings"])

    def test_unknown_higher_priority_condition_does_not_skip_to_later_match(self):
        candidate=spec()
        candidate["stages"][4]["transitions"]=[
            {"to":"charge","when":{
                "field":"discharge_ah","source":"bw600","op":"gte",
                "value":1.5,"max_gap_s":10}},
            {"to":"rest","when":{
                "field":"temperature_c","source":"native_rd","op":"lte",
                "value":30,"max_gap_s":10}},
            {"to":"finish"},
        ]
        result=route_reviewed_stage(
            candidate,current_stage="evaluate",outcome="COMPLETED",
            visits={"diagnose":1,"charge":1,"rest":1,"load":1,"evaluate":1},
            stage_results={},
            samples=[{"source":"native_rd","quality":"qualified",
                      "timestamp_s":100,"values":{"temperature_c":25}}],
            now_s=100,stage_elapsed_s=1,program_elapsed_s=100)
        self.assertEqual(result.status,"WAIT_DATA")
        self.assertIsNone(result.next_stage)

    def test_unqualified_composite_fails_before_publication(self):
        self.dependencies()
        wrong=spec()
        wrong["stages"][2]["operation"]="analysis"
        wrong["stages"][3]["operation"]="capacity"
        self.assertEqual(self.cli("publish","--kind","composite","--stdin",
                                  body=json.dumps(wrong),ok=False)["status"],"REJECTED")
        self.assertFalse((self.library/"_programs").exists())


if __name__=="__main__":
    unittest.main()
