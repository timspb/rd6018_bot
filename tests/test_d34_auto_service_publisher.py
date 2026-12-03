"""D34.33: actual reviewed model → immutable S01 → Telegram → one START.

All equipment is original VIRTUAL D08 Native/Step, not CASE-002/node104.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from battery_registry import record_service_review, upsert_battery
from pb_domain import ChargeIntent, BatteryIdentity, BatteryChemistry
from runtime.charge.evidence.manufacturer_finish_review import (
    FinishRequirement,
)
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)
from runtime.charge.programs.native_recipe_draft_library import (
    NativeRecipeDraftLibrary,
)
from runtime.charge.programs.research_program_library import (
    ResearchProgramLibrary,
)
from runtime.charge.programs.research_service_program_factory import (
    service_program_id,native_draft_name,source_backed_s01,
)
from application.research_service_program_publisher import (
    publish_current_model_s01,
)
from runtime.ui.telegram.research_program_catalog import (
    published_for_battery,program_selection_token,program_for_token,
)
from runtime.ui.telegram.research_program_browser import browser_page
from runtime.ui.telegram.start_recipe_selection_buttons import (
    _recipe_preview_keyboard,
)
from application.start_transaction_service import start_profile_transactional_result
from application.main_finish_continuation import (
    request_main_finish_off,commit_verified_main_off_to_finish,
)
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation,
)
from runtime.charge.runtime.normal_completion import complete_normal_charge
from runtime.charge.persistence import read_canonical_session
from tests.test_start_transaction_service import FakeMessage
from tests.test_d34_single_start_manufacturer_finish import (
    ResearchSingleStartManufacturerFinish,
)


class S01PublishedModel(ResearchSingleStartManufacturerFinish):
    test_v1_pinned_model_finish_preflight_and_original_main_handoff=None
    test_v2_same_original_owner_no_new_code_or_second_START=None

    async def publish_model(self):
        result=await publish_current_model_s01(
            self.app._user_recipe_catalog,"efb-70")
        self.assertIn(result.status,("PUBLISHED","ALREADY_PUBLISHED"))
        lib=self.app._user_recipe_catalog.library
        store=ResearchProgramLibrary(
            lib,NativeRecipeDraftLibrary(
                lib.root.parent/"native_recipe_drafts"))
        doc=store.load(result.program_id,result.version)
        self.assertEqual(doc["battery_id"],"efb-70")
        self.assertEqual(doc["purpose"],"routine")
        self.assertEqual(doc["id"],service_program_id("efb-70"))
        self.assertEqual(doc["stages"][0]["operation"],"diagnostics")
        self.assertEqual(doc["stages"][-1]["operation"],"disposition")
        return result,doc,store

    async def test_real_model_review_publishes_and_selects_original_full_finish(self):
        result,doc,store=await self.publish_model()
        self.assertEqual(result.status,"PUBLISHED")
        self.assertEqual(
            [x["operation"] for x in doc["stages"]],
            ["diagnostics","native","finish","disposition"])
        self.assertEqual(doc["stages"][2]["method_profile"]["document"],
                         store.load(result.program_id,1)["stages"][2][
                             "method_profile"]["document"])
        items=published_for_battery(
            self.app._user_recipe_catalog,"efb-70")
        self.assertIn((result.program_id,result.version),
                      [(x.program_id,x.version) for x in items])
        token=program_selection_token(result.program_id,result.version)
        self.assertEqual(program_for_token(
            self.app._user_recipe_catalog,"efb-70",token).program_id,
            result.program_id)
        display,buttons=browser_page(
            self.app._user_recipe_catalog,"efb-70",0)
        self.assertIn("Программы",display)
        self.assertIn("Штатный заряд + FINISH",
                      buttons.inline_keyboard[0][0].text)
        self.assertEqual(buttons.inline_keyboard[0][0].callback_data,
                         "v2_research_pick_id:"+token)
        second=await publish_current_model_s01(
            self.app._user_recipe_catalog,"efb-70")
        self.assertEqual(second.status,"ALREADY_PUBLISHED")
        self.assertEqual(store.versions(result.program_id),(1,))
        self.assertEqual(NativeRecipeDraftLibrary(
            self.app._user_recipe_catalog.library.root.parent/
            "native_recipe_drafts").versions(native_draft_name("efb-70")),
                         (1,))
        # Exact same ORIGINAL pending START, not a second admission engine.
        self.pending.research_program_id=result.program_id
        self.pending.research_program_version=result.version
        accepted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(accepted.started,accepted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        begin=await self.finish_tick(100.,output=False)
        self.assertIn("native_main",begin.get("log_event",""))
        await self.finish_tick(101.,output=False)
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+105.,
            voltage=14.,current=.2,ah=.12))
        first=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=first.native_off_witness_reference,
            observed_at_s=self.wall_base+106.)
        await self.finish_tick(110.,output=False)
        for t in (120.,180.,240.,300.,360.,420.):
            ongoing=await self.finish_tick(t,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",ongoing.get("log_event",""))
        actual=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return actual(controller,witness=witness,
                          observed_at_s=observed_at_s,
                          session_file=self.session_file)
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminal=await self.finish_tick(422.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        self.assertEqual([x[0] for x in self.edge],["arm","clear"])
        stage=await self.finish_tick(425.,output=False)
        self.assertIn("native_main -> manufacturer_finish",
                      stage.get("log_event",""))
        stage=await self.finish_tick(430.,output=False)
        self.assertIn("manufacturer_finish -> disposition",
                      stage.get("log_event",""))
        stage=await self.finish_tick(435.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      stage.get("log_event",""))
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual([e["stage"] for e in
                          host._research_sequence_cursor.research_stage_history],
                         ["diagnose","native_main","manufacturer_finish",
                          "disposition"])
        saved=read_canonical_session(self.session_file)
        self.assertEqual(saved["v2_trace_session_id"],sid)
        self.assertTrue(host._research_finish_completion.watchdog_clear_confirmed)

    async def test_main_only_revision_is_published_without_fake_factory_finish(self):
        source=replace(
            self.reviewed,requirement=FinishRequirement.MAIN_ONLY,
            program=None)
        await record_service_review(
            "efb-70",intent=ChargeIntent.NORMAL,recipe_scope="default",
            reviewed_at=965.,evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=False,
                defect_reference="independent:inspection",
                manufacturer_finish_review=source))
        first,document,library=await self.publish_model()
        self.assertEqual(first.status,"PUBLISHED")
        self.assertEqual(
            [x["operation"] for x in document["stages"]],
            ["diagnostics","native","disposition"])
        self.assertIsNone(getattr(
            self.app.charge_controller,"_research_model_finish_plan",None))
        self.pending.research_program_id=first.program_id
        self.pending.research_program_version=first.version
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.finish_tick(100.,output=False)
        await self.finish_tick(101.,output=False)
        complete_normal_charge(
            host,actions={},now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="original-model-main-only")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:reviewed-s01-main",
            observed_at_s=self.wall_base+112.,session_file=self.session_file))
        move=await self.finish_tick(113.,output=False)
        self.assertIn("native_main -> disposition",move.get("log_event",""))
        ended=await self.finish_tick(116.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",ended.get("log_event",""))
        self.assertEqual([e["stage"] for e in
                          host._research_sequence_cursor.research_stage_history],
                         ["diagnose","native_main","disposition"])

    async def test_revision_on_changed_manufacturer_method_no_mutating_history(self):
        first,doc,lib=await self.publish_model()
        changed=replace(
            self.reviewed,requirement=FinishRequirement.MAIN_ONLY,
            program=None)
        await record_service_review(
            "efb-70",intent=ChargeIntent.NORMAL,recipe_scope="default",
            reviewed_at=965.,evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=False,
                defect_reference="independent:inspection",
                manufacturer_finish_review=changed))
        next_rev=await publish_current_model_s01(
            self.app._user_recipe_catalog,"efb-70")
        self.assertEqual(next_rev.status,"PUBLISHED")
        self.assertEqual(next_rev.version,2)
        self.assertEqual(lib.versions(first.program_id),(1,2))
        self.assertIn("finish",[s["operation"] for s in
                                lib.load(first.program_id,1)["stages"]])
        self.assertNotIn("finish",[s["operation"] for s in
                                   lib.load(first.program_id,2)["stages"]])
        page,markup=browser_page(
            self.app._user_recipe_catalog,"efb-70",
            current_auto=(first.program_id,2),restrict_auto=True)
        self.assertIn("сохранено",page)
        visible=[b.callback_data for row in markup.inline_keyboard
                 for b in row if b.callback_data.startswith(
                     "v2_research_pick_id:")]
        self.assertIn("v2_research_pick_id:"+program_selection_token(
            first.program_id,2),visible)
        self.assertNotIn("v2_research_pick_id:"+program_selection_token(
            first.program_id,1),visible)
        again=await publish_current_model_s01(
            self.app._user_recipe_catalog,"efb-70")
        self.assertEqual(again.status,"ALREADY_PUBLISHED")
        self.assertEqual(lib.versions(first.program_id),(1,2))

    async def test_no_source_does_not_publish_or_create_native(self):
        new=BatteryIdentity(
            "unreviewed-test",BatteryChemistry.EFB,70.,"M","Y")
        await upsert_battery(new,updated_at=960.)
        before=self.app._user_recipe_catalog.library.root
        outcome=await publish_current_model_s01(
            self.app._user_recipe_catalog,new.battery_id)
        self.assertEqual(outcome.status,"NO_CURRENT_NORMAL_REVIEW")
        self.assertFalse((before/"_programs"/
                          service_program_id(new.battery_id)).exists())
        self.assertFalse((
            before.parent/"native_recipe_drafts"/
            native_draft_name(new.battery_id)).exists())
        invalid=await publish_current_model_s01(
            self.app._user_recipe_catalog,"missing-other")
        self.assertEqual(invalid.status,"NO_CURRENT_NORMAL_REVIEW")

    async def test_invalidated_battery_review_cannot_create_new_revision(self):
        first,doc,lib=await self.publish_model()
        changed=BatteryIdentity(
            "efb-70",BatteryChemistry.EFB,70.,"Another factory","Other")
        await upsert_battery(changed,updated_at=975.)
        outcome=await publish_current_model_s01(
            self.app._user_recipe_catalog,"efb-70")
        self.assertEqual(outcome.status,"NO_CURRENT_NORMAL_REVIEW")
        self.assertEqual(lib.versions(first.program_id),(1,))


if __name__=="__main__":
    import unittest
    unittest.main()
