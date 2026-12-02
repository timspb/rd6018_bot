"""D34 Status/History/Result from original charge_session.json atomic projection.

No extra journal, no fabricated physical OFF, no restart of a live program.
"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import subprocess
import sys
import unittest

from application.research_program_checkpoint import (
    project_research_cursor,inspect_research_checkpoint,SESSION_KEY,
)
from tests.test_d34_composite_sequence_cursor import ResearchD18CursorTests
from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from runtime.charge.programs.native_recipe_session import select_native_recipe_version
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.recipe_library import RecipeLibrary
from runtime.charge.programs.research_session_readback import inspect_existing_research_session

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/"tools"/"research_recipe_exchange.py"


class CanonicalResearchReadbackTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.stepdir=self.root/"user_recipes"
        self.stepdir.mkdir()
        self.session_file=self.root/"charge_session.json"
        # Reuse the exact fixture builders used by D18 virtual execution.
        fixture=ResearchD18CursorTests(
            methodName="test_missing_exact_D18_reviewed_profile_is_not_executable")
        fixture.setUp()
        self.fixture=fixture
        self.addCleanup(fixture.doCleanups)
        self.sid="synthetic:original-session"
        self.host=SimpleNamespace(
            _research_sequence_cursor=fixture.cursor,
            _v2_trace_session_id=self.sid,
            _v2_battery_id=fixture.cursor.plan.battery_id)
        self.library=ResearchProgramLibrary(
            RecipeLibrary(self.stepdir,max_voltage_v=17.5,max_current_a=12),
            NativeRecipeDraftLibrary(self.root/"native_recipe_drafts"))

    def test_same_atomic_charge_document_retains_exact_D18_cursor(self):
        from production_controller import create_production_charge_host
        from pb_domain import ChargeIntent
        from runtime.charge.session_atomic import complete_session_document
        owner=create_production_charge_host(object())
        owner.configure_recovery_context(
            battery_id="synthetic:lab",intent=ChargeIntent.NORMAL)
        owner.start("EFB",72)
        owner._research_sequence_cursor=self.fixture.cursor
        first=complete_session_document(
            owner,{"stage":owner.STAGE_MAIN},previous={},now_s=100.)
        self.assertIn(SESSION_KEY,first)
        self.assertEqual(
            first[SESSION_KEY]["session_id"],owner._v2_trace_session_id)
        self.assertEqual(
            first[SESSION_KEY]["program_snapshot"],self.fixture.program)
        second=complete_session_document(
            owner,{"stage":owner.STAGE_MAIN},previous=first,now_s=101.)
        self.assertEqual(second[SESSION_KEY],first[SESSION_KEY])
        # Ordinary new sessions should not inherit another program.
        owner._research_sequence_cursor=None
        with self.assertRaises(ValueError):
            complete_session_document(
                owner,{"stage":owner.STAGE_MAIN},
                previous=second,now_s=102.)

    def test_owner_projection_frozen_session_id_and_direct_review(self):
        snapshot=project_research_cursor(self.host)
        self.assertEqual(snapshot["program_id"],"nir_coupled_test")
        self.assertFalse(snapshot["allow_hardware_activation"])
        document={
            "v2_trace_session_id":self.sid,
            "v2_battery_id":"synthetic:lab",
            SESSION_KEY:snapshot,
        }
        inspected=inspect_research_checkpoint(document,session_id=self.sid,
                                               expected_program=self.fixture.program)
        self.assertEqual(inspected["status"],"RESTORED_INACTIVE_OR_RUNNING_UNVERIFIED")
        self.assertEqual(inspected["current_stage"],"diagnose")
        self.assertFalse(inspected["physical_output_off_confirmed_now"])
        document[SESSION_KEY]["session_id"]="replayed"
        with self.assertRaises(ValueError):
            inspect_research_checkpoint(document,session_id=self.sid)

    def test_full_existing_cli_status_history_result_for_composite_and_revisions(self):
        # Original published immutable version read back, never handwritten
        # runtime method snapshot or a new journal.
        self.library.steps.save({
            "id":"nir_charge","version":1,"steps":[
                {"action":"set","params":{"voltage_v":14.4,"current_a":1.5},
                 "until":{"after_seconds":3}},
                {"action":"off","params":{},"until":{"after_seconds":1}}]})
        self.library.native.save("nir_native",1,
              {"schema":1,"base_recipe_id":"native_efb_normal",
               "execution_kind":"native_authority","overrides":{}})
        from tests.test_d34_composite_research import spec
        self.library.save(spec(1))
        snapshot=project_research_cursor(self.host)
        self.session_file.write_text(json.dumps({
            "v2_trace_session_id":self.sid,"v2_battery_id":"synthetic:lab",
            SESSION_KEY:snapshot}),encoding="utf-8")
        for action in ("status","history","result"):
            command=[sys.executable,str(CLI),action,
                     "--kind","composite",
                     "--library-root",str(self.stepdir),
                     "--program-id","nir_coupled_test",
                     "--program-version","1",
                     "--session-id",self.sid,
                     "--session-file",str(self.session_file)]
            process=subprocess.run(command,cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(process.returncode,0,process.stderr)
            result=json.loads(process.stdout)
            self.assertEqual(result["program_id"],"nir_coupled_test")
            self.assertFalse(result["physical_output_off_confirmed_now"])
            self.assertEqual(result["current_stage"],"diagnose")
            if action=="history":
                self.assertEqual(result["events"],[])
            else:
                self.assertNotIn("events",result)
        self.assertEqual(inspect_existing_research_session(
            path=self.session_file,kind="composite",session_id="wrong",
            program=self.fixture.program)["status"],"NOT_FOUND")

    def test_unmatched_native_record_not_reported_as_success(self):
        self.session_file.write_text(json.dumps({
            "v2_trace_session_id":self.sid,"v2_battery_id":"synthetic:lab",
            "stage":"Main Charge"}),encoding="utf-8")
        result=inspect_existing_research_session(
            path=self.session_file,kind="native",session_id=self.sid)
        self.assertEqual(result["status"],"NOT_FOUND")


if __name__=="__main__":
    unittest.main()
