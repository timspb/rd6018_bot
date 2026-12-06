"""D34.44: a separately reviewed CONDITIONING MIX, not inherited RECOVERY.

Full original START with exact current battery, original Native and output
owner; no new power path or chemistry thresholds.
"""
from __future__ import annotations

from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch,AsyncMock
from types import SimpleNamespace
from battery_registry import record_service_review
from pb_domain import ChargeIntent
from application.research_mix_service_publisher import (
    publish_current_mix,publish_current_recovery_mix,
)
from runtime.charge.programs.research_mix_service_factory import mix_program_id
from runtime.ui.telegram.research_program_catalog import program_selection_token
from runtime.ui.telegram.research_program_browser import browser_page
from tests.test_d34_one_start_original_mix import ExistingModelMixInOriginalOneStart
from tests.test_start_transaction_service import FakeMessage


class IndependentlyReviewedConditioningMix(IsolatedAsyncioTestCase):
    tick=ExistingModelMixInOriginalOneStart.tick

    async def asyncSetUp(self):
        await ExistingModelMixInOriginalOneStart.asyncSetUp(self)
        self.conditioning_review=await record_service_review(
            "efb-70",intent=ChargeIntent.CONDITIONING,
            recipe_scope="default",reviewed_at=970.,
            evidence=replace(
                self.review_evidence,
                method_reference="independent:conditioning-mix-purpose"))
        self.pending.intent=ChargeIntent.CONDITIONING

    async def asyncTearDown(self):
        await ExistingModelMixInOriginalOneStart.asyncTearDown(self)

    async def publish(self):
        return await publish_current_mix(
            self.app._user_recipe_catalog,"efb-70",ChargeIntent.CONDITIONING)

    async def test_source_published_separately_and_model_native_matches(self):
        first=await self.publish()
        self.assertEqual(first.status,"PUBLISHED")
        self.assertTrue(first.program_id.startswith("M02_reviewed_mix_"))
        self.assertEqual(first.program_id,
            mix_program_id("efb-70",ChargeIntent.CONDITIONING,
                           self.conditioning_review))
        self.assertEqual((await self.publish()).status,"ALREADY_PUBLISHED")
        doc=self.research.load(first.program_id,first.version)
        self.assertEqual([x["operation"] for x in doc["stages"]],[
            "diagnostics","native","mix","rest","analysis","disposition"])
        self.assertEqual(doc["bindings"]["native_main"]["document"][
            "base_recipe_id"],"native_efb_conditioning")
        self.assertEqual(doc["bindings"]["reviewed_mix"]["source_recipe"],
                         "native_efb_conditioning")
        existing=await publish_current_recovery_mix(
            self.app._user_recipe_catalog,"efb-70")
        self.assertNotEqual(first.program_id,existing.program_id)
        view,buttons=browser_page(
            self.app._user_recipe_catalog,"efb-70",restrict_auto=True,
            current_auto={(first.program_id,first.version)})
        self.assertTrue(any("CONDITIONING" in b.text
            for row in buttons.inline_keyboard for b in row))

    async def test_actual_original_start_uses_separately_reviewed_conditioning(self):
        result=await self.publish()
        self.pending.research_program_id=result.program_id
        self.pending.research_program_version=result.version
        admitted=await __import__(
            "application.start_transaction_service",fromlist=[
                "start_profile_transactional_result"]).start_profile_transactional_result(
                    self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        self.assertEqual(host._service_review_binding.review_id,
                         self.conditioning_review)
        self.assertEqual(host._v2_intent,ChargeIntent.CONDITIONING)
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        self.assertIn("native_main",(
            await self.tick(100.,output=False)).get("log_event",""))
        result=await self.tick(101.,output=False)
        self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
        self.assertEqual(host._native_recipe_session_selection.base_recipe_id,
                         "native_efb_conditioning")
        self.assertEqual(host._v2_trace_session_id,sid)

    async def test_original_main_owner_enters_mix_on_actual_native_tail(self):
        published=await self.publish()
        self.pending.research_program_id=published.program_id
        self.pending.research_program_version=published.version
        self.pending.intent=ChargeIntent.CONDITIONING
        await ExistingModelMixInOriginalOneStart.test_original_main_owner_enters_mix_on_actual_native_tail(self)
    _run_original_mix_to_verified_off = (
        ExistingModelMixInOriginalOneStart._run_original_mix_to_verified_off)

    async def test_conditioning_mix_original_off_rest_d11(self):
        from runtime.charge.evidence.functional_comparison import (
            FunctionalMeasurement,FunctionalMetric,ReviewedFunctionalComparison,
        )
        from runtime.charge.evidence.service_assessment import (
            ServiceReviewEvidence,FunctionalAssessment,
        )
        result=await self.publish()
        self.pending.research_program_id=result.program_id
        self.pending.research_program_version=result.version
        self.pending.intent=ChargeIntent.CONDITIONING
        host,deadline=await self._run_original_mix_to_verified_off()
        sid=host._v2_trace_session_id
        self.assertEqual(host._v2_intent,ChargeIntent.CONDITIONING)
        self.assertEqual(host._native_recipe_session_selection.base_recipe_id,
                         "native_efb_conditioning")
        self.assertIn("native_main -> reviewed_mix",(
            await self.tick(deadline+5.,output=False)).get("log_event",""))
        self.assertIn("reviewed_mix -> rest",(
            await self.tick(deadline+6.,output=False)).get("log_event",""))
        off=host._research_mix_completed.independent_mix_off_witness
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
            self.wall_base+deadline+6.5,off,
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
        result=next(x for x in host._research_sequence_cursor.research_stage_history
                    if x["stage"]=="post_mix_review")
        self.assertEqual(result["outcome"],"GOAL_REACHED")
        self.assertEqual(result["observed"]["post_normal_function"]["source"],
                         "original_post_treatment_D11")
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),1)

    async def test_telegram_conditioning_picks_separate_original_intent(self):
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
            profile="EFB",capacity_ah=70.,intent=ChargeIntent.RECOVERY,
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
          "application.research_mix_service_publisher.publish_current_mix",
          new=AsyncMock(return_value=result)):
            await handler(call)
        self.assertEqual(pending[7].research_program_id,result.program_id)
        self.assertEqual(pending[7].intent,ChargeIntent.CONDITIONING)
        self.assertEqual(events[-1][0],"preview")
        self.assertIn("Режим START: conditioning",events[-1][1])
        self.assertEqual(events[-1][2]["reply_markup"],
                         ("start-preview","v2_battery_start"))

    async def test_revoked_conditioning_does_not_affect_recovery(self):
        first=await self.publish()
        await record_service_review(
            "efb-70",intent=ChargeIntent.CONDITIONING,
            recipe_scope="default",reviewed_at=990.,
            evidence=replace(self.review_evidence,dangerous_defect=True))
        self.assertEqual((await self.publish()).status,"NO_REVIEWED_MIX")
        unaffected=await publish_current_recovery_mix(
            self.app._user_recipe_catalog,"efb-70")
        self.assertIsNotNone(unaffected.program_id)
        self.assertEqual(self.research.versions(first.program_id),(1,))


if __name__=="__main__":
    import unittest
    unittest.main()
