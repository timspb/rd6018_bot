"""D34.42: actual reviewed R01 sources automatically reach the original library.

Uses the same isolated original virtual Step/Native/SQLite setup as D34.39.
The model S01 fixture is an existing pinned original Native, not a new charger.
"""
from __future__ import annotations


from battery_registry import record_service_review
from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import FunctionalAssessment
from application.research_r01_service_publisher import publish_current_recovery_r01
from application.research_service_program_publisher import ServicePublication
from runtime.ui.telegram.research_program_catalog import (
    published_for_battery, program_selection_token, program_for_token,
)
from runtime.ui.telegram.research_program_browser import browser_page
from tests.test_d34_original_r01_cv_one_start import (
    OriginalOneStartR01,r01_program,
)


class R01AutoCatalog(OriginalOneStartR01):
    test_adequate_post_normal_function_skips_r01_without_second_on=None
    test_real_original_one_start_normal_r01_rest_and_review=None

    async def asyncSetUp(self):
        await super().asyncSetUp()
        template=r01_program()
        model={
            "id":"S01_model_normal_virtual","version":1,
            "battery_id":"efb-70","purpose":"routine",
            "limits":{"max_total_s":1400.,"max_transitions":5},
            "stages":[template["stages"][0],template["stages"][1],
                      template["stages"][-1]],
        }
        self.research.save(model)
        self.model=ServicePublication("PUBLISHED",model["id"],1)

    async def publish_r01(self):
        return await publish_current_recovery_r01(
            self.app,"efb-70",self.model)

    async def test_real_reviewed_source_publishes_and_selects_d18_program(self):
        publications=await self.publish_r01()
        self.assertEqual(len(publications),1,publications)
        self.assertEqual(publications[0].status,"PUBLISHED")
        item=publications[0]
        doc=self.research.load(item.program_id,item.version)
        stages={s["id"]:s for s in doc["stages"]}
        self.assertEqual([s["operation"] for s in doc["stages"]],[
            "diagnostics","native","analysis","step","rest",
            "analysis","native","rest","disposition"])
        self.assertEqual(stages["native_main"]["transitions"][0]["to"],
                         "before_r01_review")
        self.assertEqual(stages["before_r01_review"]["transitions"][0][
            "when"]["status"],"NO_EFFECT")
        self.assertEqual(stages["reviewed_r01"]["completion"]["goal"]["all"][1][
            "value"],0.6)
        self.assertEqual(stages["post_r01_function"]["method_profile"][
            "document"]["review_scope"],"function:after_r01")
        self.assertEqual(stages["reviewed_r01"]["method_reference"],
                         "independent:reviewed-limited-cv")
        entries=published_for_battery(self.app._user_recipe_catalog,"efb-70")
        self.assertIn(item.program_id,[x.program_id for x in entries])
        token=program_selection_token(item.program_id,1)
        self.assertEqual(program_for_token(
            self.app._user_recipe_catalog,"efb-70",token).program_id,
            item.program_id)
        view,buttons=browser_page(
            self.app._user_recipe_catalog,"efb-70",
            restrict_auto=True,current_auto={(item.program_id,1)})
        self.assertIn("сохранено",view)
        self.assertTrue(any("R01" in button.text
            for row in buttons.inline_keyboard for button in row))
        self.assertEqual((await self.publish_r01())[0].status,
                         "ALREADY_PUBLISHED")
        self.assertEqual(self.research.versions(item.program_id),(1,))

    async def test_existing_telegram_picker_selects_composed_r01_normal_start(self):
        from types import SimpleNamespace
        from unittest.mock import patch, AsyncMock
        from tests.test_b863_recipe_selection_ingress import _Router
        from runtime.ui.telegram.start_recipe_selection_buttons import (
            install_start_recipe_selection_routes,
        )
        result=(await self.publish_r01())[0]
        self.app.router=_Router()
        async def allowed(call):
            return True
        self.app._check_chat_and_respond=allowed
        events=[]
        async def acknowledge(call,*args,**kwargs):
            events.append(("ack",args,kwargs))
        async def answer(call,text,**kwargs):
            events.append(("preview",text,kwargs))
        async def message_answer(text,**kwargs):
            events.append(("catalog",text,kwargs))
        from runtime.ui.telegram.charge import PendingStart
        selected=PendingStart(
            profile="EFB",capacity_ah=70.,intent=ChargeIntent.NORMAL,
            battery_id="efb-70",condition=self.pending.condition)
        pending={7:selected}
        install_start_recipe_selection_routes(
            self.app,pending_start=pending,
            acknowledge=acknowledge,answer=answer,
            preview_keyboard=lambda name:("original-start",name))
        handler=self.app.router.handlers["pick_research_program_handler"]
        token=program_selection_token(result.program_id,result.version)
        call=SimpleNamespace(
            data="v2_research_pick_id:"+token,
            from_user=SimpleNamespace(id=7),
            message=SimpleNamespace(answer=message_answer))
        with patch(
          "application.research_service_program_publisher.publish_current_model_s01",
          new=AsyncMock(return_value=self.model)),patch(
          "application.research_r01_service_publisher.publish_current_recovery_r01",
          new=AsyncMock(return_value=(result,))):
            await handler(call)
        self.assertEqual(pending[7].research_program_id,result.program_id)
        self.assertEqual(pending[7].intent,ChargeIntent.NORMAL)
        self.assertEqual(events[-1][0],"preview")
        self.assertIn("Режим START: normal",events[-1][1])
        self.assertEqual(events[-1][2]["reply_markup"],
                         ("original-start","v2_battery_start"))

    async def test_published_program_starts_via_original_transaction(self):
        from application.start_transaction_service import (
            start_profile_transactional_result,
        )
        from tests.test_start_transaction_service import FakeMessage
        result=(await self.publish_r01())[0]
        self.pending.research_program_id=result.program_id
        self.pending.research_program_version=result.version
        self.pending.intent=ChargeIntent.NORMAL
        started=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(started.started,started)
        host=self.app.charge_controller
        session=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        move=await self.tick(100.,output=False)
        self.assertIn("native_main",move.get("log_event",""))
        self.assertEqual(host._v2_trace_session_id,session)

    async def test_published_one_start_normal_r01_rest_d11_adequacy(self):
        from application.start_transaction_service import start_profile_transactional_result
        from application.main_post_off_rest_receipt import persist_normal_terminal_off_observation
        from runtime.charge.runtime.normal_completion import complete_normal_charge
        from runtime.charge.evidence.service_assessment import ServiceReviewEvidence
        from tests.test_d34_post_treatment_d11_in_program import paired_after_r01
        from tests.test_start_transaction_service import FakeMessage
        result=(await self.publish_r01())[0]
        self.pending.research_program_id=result.program_id
        self.pending.research_program_version=result.version
        self.pending.intent=ChargeIntent.NORMAL
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.tick(100.,output=False)
        await self.tick(101.,output=False)
        complete_normal_charge(
            host,actions={},now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="original-model-complete-before-published-R01")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:r01-published-initial",
            observed_at_s=self.wall_base+112.,session_file=self.session_file))
        self.assertIn("before_r01_review",(
            await self.tick(113.,output=False)).get("log_event",""))
        await self.tick(114.,output=False)
        await record_service_review(
            "efb-70",intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope="function:after_model_normal",
            reviewed_at=self.wall_base+115.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.INSUFFICIENT,
                history_kind="confirmed_loss",dangerous_defect=False,
                function_reference="independent:after-model-load",
                history_reference="independent:prior-loss",
                defect_reference="independent:no-dangerous-defect",
                ordinary_charge_needed=False,
                charge_need_reference="independent:charge-clear"))
        self.assertIn("before_r01_review -> reviewed_r01",(
            await self.tick(116.,output=False)).get("log_event",""))
        self.assertNotIn("RESEARCH_STOP",(
            await self.tick(117.,output=False)).get("log_event",""))
        await self.tick(120.,output=True,current=.5)
        await self.tick(121.,output=False)
        self.assertIn("reviewed_r01 -> post_r01_rest",(
            await self.tick(122.,output=False)).get("log_event",""))
        event=next(x for x in host._research_sequence_cursor.research_stage_history
                   if x["stage"]=="reviewed_r01")
        treatment=event["observed"]["model_r01"]["budget_retirement_reference"]
        await self.tick(123.,output=False)
        self.assertIn("post_r01_rest -> post_r01_function",(
            await self.tick(128.,output=False)).get("log_event",""))
        pair=paired_after_r01(
            "efb-70",treatment,self.wall_base,after_value=12.5)
        await record_service_review(
            "efb-70",intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope="function:after_r01",
            reviewed_at=self.wall_base+132.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="confirmed_loss",dangerous_defect=False,
                history_reference="independent:r01-function-history",
                defect_reference="independent:r01-inspection",
                ordinary_charge_needed=False,
                charge_need_reference="independent:charge-clear",
                functional_comparison=pair))
        await self.tick(133.,output=False)
        routed=await self.tick(136.,output=False)
        self.assertIn("post_r01_function -> disposition",
                      routed.get("log_event",""))
        completed=await self.tick(137.,output=False)
        self.assertEqual(completed.get("log_event"),
                         "RESEARCH_PROGRAM_FINISHED")
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),2)

    async def test_review_revocation_hides_old_auto_program(self):
        first=(await self.publish_r01())[0]
        from runtime.charge.evidence.service_assessment import ServiceReviewEvidence
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_r01_cv:1",reviewed_at=998.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=True,
                defect_reference="independent:revoked-R01"))
        self.assertEqual(await self.publish_r01(),())
        view,buttons=browser_page(
            self.app._user_recipe_catalog,"efb-70",
            restrict_auto=True,current_auto=set())
        self.assertFalse(any("R01" in button.text
            for row in buttons.inline_keyboard for button in row))
        self.assertEqual(self.research.versions(first.program_id),(1,))


from tests.test_d34_auto_service_publisher import S01PublishedModel


class R01WithReviewedManufacturerFinish(S01PublishedModel):
    test_real_model_review_publishes_and_selects_original_full_finish=None
    test_main_only_revision_is_published_without_fake_factory_finish=None
    test_revision_on_changed_manufacturer_method_no_mutating_history=None
    test_no_source_does_not_publish_or_create_native=None
    test_invalidated_battery_review_cannot_create_new_revision=None

    async def test_source_backed_r01_reuses_both_model_finish_visits(self):
        from types import SimpleNamespace
        from battery_registry import get_battery
        from runtime.charge.strategy.desulfation import DesulfationResearchDomain
        from runtime.charge.strategy.recovery_budget_ledger import ScopeLimits
        from runtime.charge.programs.research_r01_service_factory import source_backed_r01
        from application.research_finish_existing_owner import reviewed_finish_pairs
        from application.research_native_reentry import normal_recharge_stage
        from tests.test_d34_original_r01_cv_one_start import r01_recipe

        published,original,library=await self.publish_model()
        library.steps.save(r01_recipe())
        recipe=library.steps.load("nir_r01_cv",1)
        domain=DesulfationResearchDomain(
            "independent:R01-CV-envelope",16.5,1.,90.,.1,1.5)
        budget=SimpleNamespace(
            recipe_digest=recipe.digest,mixed=None,
            program=ScopeLimits(domain,150.,2))
        source=(await get_battery("efb-70")).identity
        review=SimpleNamespace(
            identity=source,recipe_scope="step:nir_r01_cv:1",
            evidence=SimpleNamespace(
                reviewed_budget=budget,
                method_reference="independent:R01-reviewed-CV"))
        proposed=source_backed_r01(
            review=review,recipe=recipe,model_program=original,version=1)
        pinned=library.save(proposed)
        pairs=reviewed_finish_pairs(pinned)
        self.assertEqual(len(pairs),2)
        self.assertEqual([x[1]["id"] for x in pairs],
                         ["manufacturer_finish","post_r01_finish"])
        self.assertEqual([x["id"] for x in normal_recharge_stage(pinned)],
                         ["post_r01_main"])
        self.assertEqual(pairs[0][1]["method_profile"],
                         pairs[1][1]["method_profile"])


if __name__=="__main__":
    import unittest
    unittest.main()
