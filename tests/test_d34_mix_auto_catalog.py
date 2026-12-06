"""D34.43: source-backed original virtual MIX appears without manual JSON.

The original Native recovery, MIX objective, SQLite review and D18 START
remain the only providers of electrical and scientific authority.
"""
from __future__ import annotations

from dataclasses import replace
from unittest.mock import patch,AsyncMock
from types import SimpleNamespace

from battery_registry import record_service_review,upsert_battery
from pb_domain import ChargeIntent,BatteryChemistry,BatteryIdentity
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)
from runtime.charge.programs.research_mix_service_factory import (
    mix_program_id,mix_draft_name,
)
from application.research_mix_service_publisher import publish_current_recovery_mix
from runtime.ui.telegram.research_program_catalog import (
    program_selection_token,program_for_token,published_for_battery,
)
from runtime.ui.telegram.research_program_browser import browser_page
from tests.test_d34_one_start_original_mix import ExistingModelMixInOriginalOneStart


class AutoReviewedMix(ExistingModelMixInOriginalOneStart):
    async def publish(self):
        return await publish_current_recovery_mix(
            self.app._user_recipe_catalog,"efb-70")

    async def test_source_publishes_original_mix_and_browser_idempotently(self):
        first=await self.publish()
        self.assertEqual(first.status,"PUBLISHED")
        self.assertEqual(first.program_id,
                         mix_program_id("efb-70",ChargeIntent.RECOVERY,self.review_id))
        self.assertEqual(first.version,1)
        item=self.research.load(first.program_id,first.version)
        self.assertEqual([x["operation"] for x in item["stages"]],[
            "diagnostics","native","mix","rest","analysis","disposition"])
        self.assertEqual(item["bindings"]["native_main"]["document"][
            "base_recipe_id"],"native_efb_recovery")
        self.assertEqual(item["bindings"]["reviewed_mix"]["source_recipe"],
                         "native_efb_recovery")
        from application.research_mix_existing_owner import reviewed_mix_pair
        native,mix=reviewed_mix_pair(item)
        self.assertEqual(native["id"],"native_main")
        self.assertEqual(mix["id"],"reviewed_mix")
        self.assertEqual(mix["method_reference"],"native_efb_recovery")
        listing=published_for_battery(self.app._user_recipe_catalog,"efb-70")
        self.assertIn(first.program_id,[x.program_id for x in listing])
        token=program_selection_token(first.program_id,first.version)
        self.assertEqual(program_for_token(
            self.app._user_recipe_catalog,"efb-70",token).program_id,
            first.program_id)
        view,buttons=browser_page(
            self.app._user_recipe_catalog,"efb-70",restrict_auto=True,
            current_auto={(first.program_id,first.version)})
        self.assertIn("сохранено",view)
        self.assertTrue(any("MIX" in button.text
            for row in buttons.inline_keyboard for button in row))
        self.assertEqual((await self.publish()).status,"ALREADY_PUBLISHED")
        self.assertEqual(self.research.versions(first.program_id),(1,))

    async def test_telegram_choice_pins_current_mix_recovery_start(self):
        from runtime.ui.telegram.charge import PendingStart
        from runtime.ui.telegram.start_recipe_selection_buttons import (
            install_start_recipe_selection_routes,
        )
        from tests.test_b863_recipe_selection_ingress import _Router
        result=await self.publish()
        self.app.router=_Router()
        async def allowed(call):
            return True
        self.app._check_chat_and_respond=allowed
        events=[]
        async def acknowledge(call,*args,**kwargs):
            events.append(("ack",args,kwargs))
        async def answer(call,text,**kwargs):
            events.append(("preview",text,kwargs))
        pending={7:PendingStart(
            profile="EFB",capacity_ah=70.,intent=ChargeIntent.NORMAL,
            battery_id="efb-70",condition=self.pending.condition)}
        install_start_recipe_selection_routes(
            self.app,pending_start=pending,
            acknowledge=acknowledge,answer=answer,
            preview_keyboard=lambda name:("start-preview",name))
        handler=self.app.router.handlers["pick_research_program_handler"]
        token=program_selection_token(result.program_id,result.version)
        call=SimpleNamespace(
            data="v2_research_pick_id:"+token,
            from_user=SimpleNamespace(id=7),
            message=SimpleNamespace(answer=lambda *a,**kw:None))
        with patch(
          "application.research_mix_service_publisher.publish_current_recovery_mix",
          new=AsyncMock(return_value=result)):
            await handler(call)
        self.assertEqual(pending[7].research_program_id,result.program_id)
        self.assertEqual(pending[7].intent,ChargeIntent.RECOVERY)
        self.assertEqual(events[-1][0],"preview")
        self.assertIn("Режим START: recovery",events[-1][1])
        self.assertEqual(events[-1][2]["reply_markup"],
                         ("start-preview","v2_battery_start"))

    async def test_edited_independent_objective_publishes_new_revision(self):
        first=await self.publish()
        updated=replace(
            self.review_evidence,
            method_reference="independent:mix-reviewed-new-revision")
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,recipe_scope="default",
            reviewed_at=990.,evidence=updated)
        new=await self.publish()
        # Each changed independent review gets a distinct pinned identity;
        # old selection tokens must not continue matching a new review.
        self.assertEqual(new.status,"PUBLISHED")
        self.assertNotEqual(new.program_id,first.program_id)
        self.assertEqual(new.version,1)
        self.assertEqual(self.research.versions(first.program_id),(1,))
        self.assertEqual(self.research.versions(new.program_id),(1,))
        page,buttons=browser_page(
            self.app._user_recipe_catalog,"efb-70",restrict_auto=True,
            current_auto={(new.program_id,new.version)})
        callbacks=[b.callback_data for row in buttons.inline_keyboard for b in row
                   if b.callback_data.startswith("v2_research_pick_id:")]
        self.assertIn("v2_research_pick_id:"+
                      program_selection_token(new.program_id,new.version),callbacks)
        self.assertNotIn("v2_research_pick_id:"+
                         program_selection_token(first.program_id,first.version),
                         callbacks)

    async def test_published_mix_uses_original_one_start(self):
        from application.start_transaction_service import start_profile_transactional_result
        from tests.test_start_transaction_service import FakeMessage
        result=await self.publish()
        self.pending.research_program_id=result.program_id
        self.pending.research_program_version=result.version
        self.pending.intent=ChargeIntent.RECOVERY
        started=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(started.started,started)
        host=self.app.charge_controller
        self.assertEqual(host._service_review_binding.review_id,self.review_id)
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        self.assertIn("native_main",(
            await self.tick(100.,output=False)).get("log_event",""))
        first=await self.tick(101.,output=False)
        self.assertNotIn("RESEARCH_STOP",first.get("log_event",""))
        self.assertEqual(host._native_recipe_session_selection.base_recipe_id,
                         "native_efb_recovery")
        self.assertEqual(host._v2_trace_session_id,sid)

    async def test_published_native_mix_physical_off_rest_and_d11(self):
        from runtime.charge.evidence.functional_comparison import (
            FunctionalMeasurement,FunctionalMetric,ReviewedFunctionalComparison,
        )
        result=await self.publish()
        self.pending.research_program_id=result.program_id
        self.pending.research_program_version=result.version
        self.pending.intent=ChargeIntent.RECOVERY
        host,deadline=await self._run_original_mix_to_verified_off()
        sid=host._v2_trace_session_id
        from runtime.charge.persistence import read_canonical_session
        raw=read_canonical_session(self.session_file)
        self.assertEqual(raw["v2_trace_session_id"],sid)
        self.assertIn("native_main -> reviewed_mix",(
            await self.tick(deadline+5.,output=False)).get("log_event",""))
        self.assertIn("reviewed_mix -> rest",(
            await self.tick(deadline+6.,output=False)).get("log_event",""))
        proof=host._research_mix_completed.independent_mix_off_witness
        await self.tick(deadline+11.,output=False)
        self.assertIn("rest -> post_mix_review",(
            await self.tick(deadline+16.,output=False)).get("log_event",""))
        def measured(value,stamp,ref):
            return FunctionalMeasurement(
                "efb-70",FunctionalMetric.MATCHED_START_LOAD_VOLTAGE_V,
                value,.05,self.wall_base+stamp,ref,
                "independent:matched-mix-load-protocol",
                "independent:reproducible-charge-rest",25.,True)
        paired=ReviewedFunctionalComparison(
            measured(11.8,114.,"independent:before-mix"),
            measured(12.5,deadline+18.,"independent:after-rest-mix"),
            self.wall_base+deadline+6.5,proof,
            "independent:mix-comparison",.1,12.,1.)
        await record_service_review(
            "efb-70",intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope="function:after_mix",
            reviewed_at=self.wall_base+deadline+19.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="confirmed_loss",
                history_reference="independent:prior-usable-loss",
                dangerous_defect=False,
                defect_reference="independent:inspection",
                ordinary_charge_needed=False,
                charge_need_reference="independent:charge-complete",
                functional_comparison=paired))
        route={}
        for delta in (20.,25.,30.,35.):
            route=await self.tick(deadline+delta,output=False)
            self.assertNotIn("RESEARCH_STOP",route.get("log_event",""))
            if route.get("log_event")=="RESEARCH_PROGRAM_FINISHED":
                break
        self.assertEqual(route.get("log_event"),"RESEARCH_PROGRAM_FINISHED")
        history=host._research_sequence_cursor.research_stage_history
        function=next(x for x in history if x["stage"]=="post_mix_review")
        self.assertEqual(function["outcome"],"GOAL_REACHED")
        self.assertEqual(function["observed"]["post_normal_function"]["source"],
                         "original_post_treatment_D11")
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),1)

    async def test_revoked_original_mixing_purpose_hides_old_version(self):
        first=await self.publish()
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,recipe_scope="default",
            reviewed_at=990.,evidence=replace(
                self.review_evidence,dangerous_defect=True))
        self.assertEqual((await self.publish()).status,"NO_REVIEWED_MIX")
        view,buttons=browser_page(
            self.app._user_recipe_catalog,"efb-70",
            restrict_auto=True,current_auto=set())
        self.assertFalse(any("MIX" in btn.text
            for row in buttons.inline_keyboard for btn in row))
        self.assertEqual(self.research.versions(first.program_id),(1,))

    async def test_agm_is_not_licensed_by_efb_mix_review(self):
        from runtime.charge.evidence.service_assessment import MixObjective
        agm=BatteryIdentity(
            "another-agm",BatteryChemistry.AGM,70.,"Virtual Maker","AGM")
        await upsert_battery(agm,updated_at=990.)
        with self.assertRaisesRegex(
                ValueError,"mix_objective_battery_chemistry_mismatch"):
            await record_service_review(
                agm.battery_id,intent=ChargeIntent.RECOVERY,recipe_scope="default",
                reviewed_at=995.,
                evidence=replace(self.review_evidence,
                                 mix_objective=MixObjective(
                                     "EFB","independent:review-for-other-chemistry",
                                     True,True,True)))
        refused=await publish_current_recovery_mix(
            self.app._user_recipe_catalog,agm.battery_id)
        self.assertEqual(refused.status,"NO_REVIEWED_MIX")

    async def test_unrelated_battery_has_no_source_based_mix(self):
        other=BatteryIdentity(
            "another-efb",BatteryChemistry.EFB,70.,"Virtual Maker","EFB")
        await upsert_battery(other,updated_at=990.)
        published=await publish_current_recovery_mix(
            self.app._user_recipe_catalog,"another-efb")
        self.assertEqual(published.status,"NO_REVIEWED_MIX")
        self.assertFalse((
            self.app._user_recipe_catalog.library.root/"_programs"/
            mix_program_id("another-efb",ChargeIntent.RECOVERY,1)).exists())


if __name__=="__main__":
    import unittest
    unittest.main()
