"""D34 one canonical non-energizing START -> original owner Step/CV/REST/repeat.

No physical hardware: original START transaction, original charge_session_tick,
original durable RecipeSession/ExecutionPort adapter, original D18 cursor and
single canonical session persistence all run. Two immutable versions need no
source changes between starts.
"""
from __future__ import annotations

import json
import tempfile
import time
import types
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock,patch

from pb_domain import ChargeIntent,BatteryCondition
from runtime.safety.output_policy import EnableResult
from application.start_service_review import StartServiceReview
from runtime.charge.evidence.service_assessment import RecoveryReview
from tests.test_start_transaction_service import FakeApp,FakePort,FakeMessage
from application.start_transaction_service import start_profile_transactional_result
from application.charge_session_tick import run_charge_session_tick
from runtime.charge.programs.recipe_catalog import RecipeCatalog
from runtime.charge.programs.recipe_library import RecipeLibrary
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from application.research_program_checkpoint import SESSION_KEY
from application.research_session_readback import inspect_existing_research_session
from tests.test_d08_main_native_evidence import live as native
from tests.test_d08_exposure_trace import add_exposure_fields


class VirtualOriginalPort(FakePort):
    def __init__(self,hass,result):
        super().__init__(hass,result)
        self.physical=[]
    async def enable(self,intent,**kwargs):
        self.physical.append(("enable",intent.requested_voltage_v))
        self.hass.live["switch"]="on"
        self.hass.live["current"]=.9
        return types.SimpleNamespace(accepted=True,verified=True)
    async def apply_intent(self,intent,**kwargs):
        self.physical.append(("set",intent.requested_voltage_v))
        return types.SimpleNamespace(accepted=True,verified=True)
    async def disable(self,intent,**kwargs):
        self.physical.append(("off",intent.requested_voltage_v))
        self.hass.live["switch"]="off"
        self.hass.live["current"]=0.
        return types.SimpleNamespace(
            accepted=True,verified=True,
            native_off_witness_reference=(
                "execution-port-off:virtual-"+str(len(self.physical))))
    async def request_verified_off(self):
        self.physical.append(("containment_off",0))
        self.hass.live["switch"]="off"
        return True


def research_doc(version):
    condition={"all":[
        {"field":"is_cv","source":"native_rd","op":"gte","value":.5,
         "hold_s":10,"max_gap_s":5},
        {"field":"current_a","source":"native_rd","op":"lte",
         "value":1.1 if version==1 else 1.2,
         "hold_s":10,"max_gap_s":5},
        {"field":"current_a","source":"native_rd","op":"regression_lte",
         "value":-.015,"rate_unit":"per_s",
         "window_s":10,"max_gap_s":5},
    ]}
    return {
        "id":"nir_single_start","version":version,"battery_id":"efb-70",
        "purpose":"research","limits":{"max_total_s":500,"max_transitions":20},
        "stages":[
            {"id":"diagnose","operation":"diagnostics",
             "limits":{"max_s":30}},
            {"id":"charge","operation":"step",
             "recipe":{"name":"nir_charge","version":1},
             "limits":{"max_s":80,"current_a":2.,
                       "max_sample_gap_s":8.},
             "completion":{"goal":condition},
             "max_visits":2},
            {"id":"rest","operation":"rest",
             "working_s":2 if version==1 else 3,
             "limits":{"max_s":25},"max_visits":2},
            {"id":"evaluate","operation":"analysis",
             "limits":{"max_s":10},"max_visits":2,
             "on_repeat_exhausted":"disposition",
             "transitions":[
                 {"to":"charge","when":{"stage":"charge",
                                        "status":"GOAL_REACHED"}},
                 {"to":"disposition"}]},
            {"id":"disposition","operation":"disposition",
             "limits":{"max_s":20}},
        ],
    }


def native_at(t,*,output=False,current=0.,mode=0):
    report=native(t,current=current,output=int(bool(output)),mode=mode)
    add_exposure_fields(report,power=14.7*current)
    report["switch"]="on" if output else "off"
    return report


class OriginalStartCompositionAcceptance(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.root=tempfile.TemporaryDirectory(prefix="rd-d34-one-start-")
        self.addCleanup(self.root.cleanup)
        self.session_file=Path(self.root.name)/"charge_session.json"
        self.recipe_root=Path(self.root.name)/"user_recipes"
        self.recipe_root.mkdir()
        lib=RecipeLibrary(self.recipe_root,max_voltage_v=15.5,max_current_a=7.2)
        lib.save({
            "id":"nir_charge","version":1,"steps":[
                {"action":"set","params":{"voltage_v":14.4,"current_a":1.5},
                 "until":{"after_seconds":70}},
                {"action":"off","params":{},"until":{"after_seconds":1}},
            ]})
        native_store=NativeRecipeDraftLibrary(Path(self.root.name)/"native_recipe_drafts")
        self.research=ResearchProgramLibrary(lib,native_store)
        self.research.save(research_doc(1))
        self.research.save(research_doc(2))
        self.app=FakeApp(EnableResult(enabled=True))
        self.app._user_recipe_catalog=RecipeCatalog(lib)
        self.app.session_path=self.session_file
        self.app.execution_port=VirtualOriginalPort(
            self.app.hass,EnableResult(enabled=True))
        self._patches=[
            patch("application.start_transaction_service.get_or_create_execution_port",
                  side_effect=lambda app:app.execution_port),
            patch("application.start_transaction_service.review_automatic_start",
                  new=AsyncMock(return_value=StartServiceReview(
                      RecoveryReview.CANDIDATE_REVIEWED))),
            patch("runtime.charge.persistence.SESSION_FILE",str(self.session_file)),
            patch("charge_controller.SESSION_FILE",str(self.session_file)),
        ]
        for item in self._patches:
            item.start()
            self.addCleanup(item.stop)
        self.pending=types.SimpleNamespace(
            profile="EFB",capacity_ah=70.,intent=ChargeIntent.RECOVERY,
            condition=BatteryCondition.UNKNOWN,battery_id="efb-70",
            recipe_id=None,recipe_version=None,
            native_recipe_name=None,native_recipe_version=None,
            research_program_id="nir_single_start",
            research_program_version=1)

    async def asyncTearDown(self):
        import database
        await database.close_db()

    async def tick(self,t,*,output=False,current=0.,mode=0):
        report=native_at(t,output=output,current=current,mode=mode)
        # Production polls the Native callback under its original owner lock;
        # every input here is independently synthesised virtual hardware.
        with patch("application.research_program_tick.time.monotonic",
                   return_value=float(t)),patch(
                   "application.research_program_tick.time.time",
                   return_value=float(1000+t)):
            return await run_charge_session_tick(
                self.app.charge_controller,14.7,float(current),25.,
                mode==0,float(t)/3600,bool(output),
                native_live=report,is_cc=mode==1)

    async def run_version(self,version):
        self.pending.research_program_version=version
        message=FakeMessage()
        result=await start_profile_transactional_result(
            self.app,message,self.pending)
        self.assertTrue(result.started, (result,message.answers))
        self.assertEqual(result.persistence_status.value,"COMMITTED")
        self.assertEqual(self.app.execution_port.physical,[])
        host=self.app.charge_controller
        self.assertEqual(host._research_sequence_cursor.position,0)
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        self.assertIn(SESSION_KEY,json.loads(self.session_file.read_text()))
        t=100.
        # One START followed exclusively by existing automatic tick.
        actions=await self.tick(t,output=False)
        self.assertIn("RESEARCH_STAGE_ADVANCED",actions.get("log_event",""))
        self.assertEqual(self.app.execution_port.physical,[])
        for visit in (1,2):
            t+=1
            first=await self.tick(t,output=False)
            self.assertEqual(first,{})
            self.assertEqual(
                [x[0] for x in self.app.execution_port.physical].count("enable"),
                visit)
            # Charge actually passes across its CV/decay composite condition;
            # it does NOT await the timed 70-s endpoint and needs no new START.
            for index in range(5):
                t+=5
                current=(1.1-.1*index)
                actions=await self.tick(
                    t,output=True,current=current,mode=0)
                if "RESEARCH_STAGE_ADVANCED charge" in actions.get("log_event",""):
                    break
            self.assertEqual(
                host._research_sequence_cursor.research_stage_history[-1]["outcome"],
                "GOAL_REACHED",(actions,host._research_sequence_cursor))
            self.assertTrue(
                host._research_sequence_cursor.research_stage_history[-1][
                    "verified_off_reference"].startswith("execution-port-off:"))
            self.assertEqual(self.app.hass.live["switch"],"off")
            t+=1
            await self.tick(t,output=False)
            t+=4
            await self.tick(t,output=False)
            self.assertEqual(
                host._research_sequence_cursor.plan.steps[
                    host._research_sequence_cursor.position].reference,
                "evaluate")
            t+=1
            eval_action=await self.tick(t,output=False)
            next_stage=("charge" if visit==1 else "disposition")
            self.assertIn(next_stage,eval_action.get("log_event",""))
        t+=1
        final=await self.tick(t,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      final.get("log_event",""))
        self.assertEqual([x[0] for x in self.app.execution_port.physical],
                         ["enable","off","enable","off"])
        original_session=host._research_session_id
        saved=inspect_existing_research_session(
            path=self.session_file,kind="composite",session_id=original_session,
            program=self.research.load("nir_single_start",version))
        self.assertEqual(saved["status"],"RECIPE_SEQUENCE_FINISHED")
        self.assertEqual(saved["stage_visits"]["charge"],2)
        self.assertGreater(
            saved["observed_program_dose"]["observed_charge_ah"],0.)
        self.assertGreater(
            saved["observed_program_dose"]["observed_charge_wh"],0.)
        self.assertEqual(len(saved["events"]),8)
        self.assertEqual(saved["events"][-1]["stage"],"disposition")
        self.assertFalse(saved["physical_output_off_confirmed_now"])

    async def test_v1_one_START_and_two_auto_qualified_CV_visits(self):
        await self.run_version(1)

    async def test_v2_same_code_only_new_published_revision(self):
        await self.run_version(2)


if __name__=="__main__":
    import unittest
    unittest.main()
