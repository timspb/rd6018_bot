"""D34 positive immutable publication and the REAL existing durable recipe runner.

All execution uses FakePort in isolated storage: never contacts node104.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

from application.recipe_existing_session import advance_in_existing_session
from application.recipe_session_lifecycle import RecipeSession
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.execution_intent.models import SafetyContext
from runtime.charge.programs.recipe_library import RecipeLibrary
from runtime.charge.programs.recipe_journal import append_event
from runtime.charge.programs.recipe_exchange_status import inspect_recipe_run
from tests.test_user_recipe_full_cycle import FakePort

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/"tools"/"research_recipe_exchange.py"


class PositiveExchangeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.library=Path(self.temp.name)/"user_recipes"
        self.library.mkdir()

    def cli(self,action,*flags,body=None,ok=True):
        args=[sys.executable,str(CLI),action,"--library-root",str(self.library),*flags]
        process=subprocess.run(args,input=body,capture_output=True,text=True,cwd=ROOT)
        self.assertEqual(process.returncode,0 if ok else 2,process.stderr)
        return json.loads(process.stdout if ok else process.stderr)

    @staticmethod
    def doc(version,duration):
        return {"id":"nir_offline_interface_fixture","version":version,"steps":[
            {"action":"set","params":{"voltage_v":14.6,"current_a":1.5},
             "until":{"after_seconds":duration}},
            {"action":"off","params":{},"until":{"after_seconds":2}},
        ]}

    def test_agent_stdin_publish_two_revisions_then_owner_history_status(self):
        published=[]
        for version,duration in ((1,6),(2,10)):
            body=json.dumps(self.doc(version,duration))
            response=self.cli("publish","--stdin","--expected-previous",
                              str(version-1),body=body)
            self.assertEqual(response["status"],"PUBLISHED")
            published.append(response["digest"])
            self.assertEqual(self.cli("publish","--stdin","--expected-previous",
                                      str(version-1),body=body)["status"],
                             "ALREADY_PUBLISHED")
            readback=self.cli("readback","--id","nir_offline_interface_fixture",
                              "--version",str(version))
            self.assertEqual(response["digest"],readback["digest"])
            self.assertEqual(readback["document"]["version"],version)
        self.assertNotEqual(published[0],published[1])
        bad=self.cli("publish","--stdin","--expected-previous","0",
                     body=json.dumps(self.doc(2,10)),ok=False)
        self.assertEqual(bad["status"],"REJECTED")

        async def run_version(version,duration):
            store=RecipeLibrary(self.library,max_voltage_v=15.5,max_current_a=7.2)
            recipe=store.load("nir_offline_interface_fixture",version)
            session_id="nir_run_"+str(version)
            folder=self.library/"_runs"/session_id
            session=RecipeSession(recipe,RecipeExecutionIdentity(session_id,"trace"))
            port=FakePort()
            port.output=False
            host=SimpleNamespace(OVP_OFFSET=.1,OCP_OFFSET=.1,
                                 _cap_current=lambda value:value)
            for now in (100.,100.+duration,102.+duration):
                session,receipt=await advance_in_existing_session(
                    session,host=host,port=port,now_s=now,
                    measurements={"voltage":14.6,"current":.1,"temperature":25.},
                    safety_context=SafetyContext(),voltage_ceiling_v=15.5,
                    state_path=folder/"runner.json",journal_path=folder/"events.jsonl")
                self.assertIsNotNone(receipt)
                self.assertTrue(receipt.verified)
            self.assertTrue(session.state.completed)
            self.assertFalse(port.output)
            self.assertEqual([x[0] for x in port.actions],
                             ["enable","off","off"])
            return session_id,recipe

        for version,duration in ((1,6),(2,10)):
            session_id,recipe=asyncio.run(run_version(version,duration))
            history=self.cli("history","--session-id",session_id)
            self.assertEqual(history["digest"],recipe.digest)
            self.assertEqual(history["status"],"RECIPE_TERMINAL_VERIFIED")
            self.assertEqual([e["event"] for e in history["events"]],
                             ["PENDING","VERIFIED"]*3+["COMPLETE"])
            result=self.cli("result","--session-id",session_id)
            self.assertTrue(result["runner_completed"])
            self.assertEqual(result["status"],"RECIPE_TERMINAL_VERIFIED")
            self.assertFalse(result["chemical_goal_qualified"])
            self.assertFalse(result["current_physical_output_off_verified"])

    def test_stop_request_does_not_claim_confirmed_output_off(self):
        body=json.dumps(self.doc(1,6))
        self.cli("publish","--stdin","--expected-previous","0",body=body)
        lib=RecipeLibrary(self.library,max_voltage_v=15.5,max_current_a=7.2)
        recipe=lib.load("nir_offline_interface_fixture",1)
        journal=self.library/"_runs"/"stopped"/"events.jsonl"
        append_event(journal,session_id="stopped",
                     recipe_id=recipe.recipe_id,version=recipe.version,
                     digest=recipe.digest,event="STOP_REQUESTED",detail="manual")
        status=inspect_recipe_run(lib,"stopped")
        self.assertEqual(status["status"],"STOP_REQUESTED")
        self.assertFalse(status["current_physical_output_off_verified"])

    def test_duplicate_keys_and_large_input_rejected_without_publication(self):
        raw='{"id":"a","id":"b","version":1,"steps":[]}'
        self.assertEqual(self.cli("publish","--stdin",body=raw,ok=False)["status"],
                         "REJECTED")
        self.assertEqual(self.cli("publish","--stdin",
                                  body=" "* (256*1024+1),ok=False)["status"],
                         "REJECTED")
        self.assertEqual(list(self.library.iterdir()),[])


if __name__=="__main__":
    unittest.main()
