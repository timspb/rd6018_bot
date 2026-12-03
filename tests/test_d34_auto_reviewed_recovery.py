"""D34.34 reviewed recovery auto-publishing; ORIGINAL virtual R18/Step owner.

No electrical defaults, no offline D18/BW promotion, no node104/CASE-002.
"""
from __future__ import annotations

from dataclasses import replace
from unittest import IsolatedAsyncioTestCase

from pb_domain import ChargeIntent,BatteryIdentity,BatteryChemistry
from battery_registry import record_service_review,upsert_battery
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment,ServiceReviewEvidence,
)
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
from runtime.charge.programs.research_program_library import (
    ResearchProgramLibrary,
)
from runtime.charge.programs.native_recipe_draft_library import (
    NativeRecipeDraftLibrary,
)
from runtime.charge.programs.research_reviewed_recovery_factory import (
    recovery_program_id,source_backed_r02,
)
from application.research_reviewed_recovery_publisher import (
    publish_current_recovery_r02,
)
from runtime.ui.telegram.research_program_catalog import (
    published_for_battery,program_selection_token,program_for_token,
)
from runtime.ui.telegram.research_program_browser import browser_page
from application.start_transaction_service import start_profile_transactional_result
from application.research_session_readback import inspect_existing_research_session
from application.recovery_budget_store import read_budget
from tests.test_start_transaction_service import FakeMessage
from tests.test_d34_one_start_original_desulf_budget import (
    OriginalDesulfOneStart,
)


class R02ReviewedAutoPublication(OriginalDesulfOneStart):
    # Parent's own source-owner acceptance remains in its source test module.
    test_source_published_exact_recovery_step_and_review=None
    test_one_start_original_budget_RESERVE_SET_OFF_SETTLE_RETIRE_REST=None
    test_first_set_rejects_conflicting_output_state=None
    test_terminal_r18_still_on_cannot_complete_treatment=None
    test_original_budget_halt_blocks_terminal_success=None
    test_standalone_numeric_review_remains_on_hold=None
    test_missing_original_physical_source_refuses_before_first_ON=None
    test_superseded_review_does_not_authorize_first_SET=None
    test_missing_physical_clock_never_reserves_or_enables=None

    def method_library(self):
        step=self.app._user_recipe_catalog.library
        return ResearchProgramLibrary(
            step,NativeRecipeDraftLibrary(
                step.root.parent/"native_recipe_drafts"))

    async def publish(self):
        revisions=await publish_current_recovery_r02(self.app,"efb-70")
        self.assertEqual(len(revisions),1,revisions)
        self.assertIn(revisions[0].status,("PUBLISHED","ALREADY_PUBLISHED"))
        return revisions[0],self.method_library().load(
            revisions[0].program_id,revisions[0].version)

    async def test_source_backed_review_to_telegram_one_start_full_budget_OFF(self):
        published,doc=await self.publish()
        self.assertEqual(published.status,"PUBLISHED")
        scope="step:nir_budgeted_desulf:1"
        self.assertEqual(doc["id"],recovery_program_id("efb-70",scope))
        self.assertEqual(doc["purpose"],"recovery")
        self.assertEqual([x["operation"] for x in doc["stages"]],
                         ["diagnostics","desulf","disposition"])
        stage=doc["stages"][1]
        self.assertEqual(stage["limits"]["max_s"],self.plan.program.max_wall_s)
        self.assertEqual(stage["method_reference"],self.review_evidence.method_reference)
        self.assertEqual(doc["bindings"]["reviewed_desulf"]["digest"],
                         self.recipe.digest)
        self.assertEqual(doc["bindings"]["reviewed_desulf"]["kind"],"step")
        listing=published_for_battery(self.app._user_recipe_catalog,"efb-70")
        self.assertEqual(
            [x.program_id for x in listing if x.program_id==doc["id"]],
            [doc["id"]])
        token=program_selection_token(doc["id"],1)
        self.assertEqual(program_for_token(
            self.app._user_recipe_catalog,"efb-70",token).program_id,doc["id"])
        body,buttons=browser_page(
            self.app._user_recipe_catalog,"efb-70",
            restrict_auto=True,current_auto={(doc["id"],1)})
        self.assertIn("сохранено",body)
        self.assertTrue(any("Восстановление" in btn.text
            for row in buttons.inline_keyboard for btn in row))
        self.pending.research_program_id=doc["id"]
        self.pending.research_program_version=1
        self.pending.intent=ChargeIntent.RECOVERY
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        diagnose=await self.tick(100.,output=False)
        self.assertIn("reviewed_desulf",diagnose.get("log_event",""))
        self.assertEqual(self.app.execution_port.physical,[])
        enable=await self.tick(101.,output=False)
        self.assertEqual(enable,{})
        self.assertEqual(
            self.app.execution_port.physical,[("enable",16.3)])
        bound=host._research_stage_binding.reviewed_budget.identity
        self.assertEqual(bound.review_id,self.review_id)
        self.assertEqual(bound.recipe_digest,self.recipe.digest)
        first=await self.tick(104.,output=True,current=.5)
        self.assertEqual(first,{})
        await self.tick(105.,output=False)
        _,ledger=await read_budget(bound)
        self.assertEqual(ledger.retirement.reason,
                         "recipe_completed_verified_terminal_off")
        advanced=await self.tick(106.,output=False)
        self.assertIn("reviewed_desulf -> disposition",
                      advanced.get("log_event",""))
        finished=await self.tick(107.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",
                      finished.get("log_event",""))
        self.assertEqual(
            [x[0] for x in self.app.execution_port.physical],
            ["enable","off","off"])
        self.assertEqual(host._v2_trace_session_id,sid)
        readback=inspect_existing_research_session(
            path=self.session_file,kind="composite",session_id=sid,
            program=self.method_library().load(doc["id"],1))
        self.assertEqual(readback["status"],"RECIPE_SEQUENCE_FINISHED")
        event=next(e for e in readback["events"]
                   if e["stage"]=="reviewed_desulf")
        self.assertEqual(event["observed"]["model_desulf"]["completed_phases"],
                         ["step:0"])
        self.assertFalse(event["observed"]["model_desulf"][
            "chemical_effect_qualified"])
        self.assertFalse(readback["chemical_goal_qualified"])

    async def test_real_telegram_selects_reviewed_recovery_intent_and_rechecks(self):
        from types import SimpleNamespace
        from runtime.ui.telegram.charge import PendingStart
        from runtime.ui.telegram.start_recipe_selection_buttons import (
            install_start_recipe_selection_routes,
        )
        from tests.test_b863_recipe_selection_ingress import _Router
        router=_Router()
        self.app.router=router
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
        pending=PendingStart(
            profile="EFB",capacity_ah=70.,intent=ChargeIntent.NORMAL,
            battery_id="efb-70",condition=self.pending.condition)
        selected={7:pending}
        install_start_recipe_selection_routes(
            self.app,pending_start=selected,
            acknowledge=acknowledge,answer=answer,
            preview_keyboard=lambda name: ("original-preview",name))
        handler=router.handlers["pick_research_program_handler"]
        call=SimpleNamespace(
            data="v2_research_list:0",
            from_user=SimpleNamespace(id=7),
            message=SimpleNamespace(answer=message_answer))
        await handler(call)
        self.assertIn("Восстановление",events[-1][2]["reply_markup"].
                      inline_keyboard[0][0].text)
        publications=await publish_current_recovery_r02(self.app,"efb-70")
        self.assertEqual(len(publications),1)
        item=publications[0]
        call.data="v2_research_pick_id:"+program_selection_token(
            item.program_id,item.version)
        await handler(call)
        self.assertEqual(selected[7].intent,ChargeIntent.RECOVERY)
        self.assertEqual(selected[7].research_program_id,item.program_id)
        self.assertEqual(selected[7].research_program_version,1)
        self.assertIsNone(selected[7].native_recipe_name)
        self.assertEqual(events[-1][0],"preview")
        self.assertIn("Режим START: recovery",events[-1][1])
        self.assertEqual(events[-1][2]["reply_markup"],
                         ("original-preview","v2_battery_start"))
        # Old Telegram button must stop resolving the original R02 if the
        # exact method review has been independently superseded.
        changed=replace(self.review_evidence,dangerous_defect=True)
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1",
            reviewed_at=975.,evidence=changed)
        selected[7]=pending
        await handler(call)
        self.assertEqual(selected[7].intent,ChargeIntent.NORMAL)
        self.assertIsNone(selected[7].research_program_id)
        self.assertEqual(events[-1][0],"ack")
        self.assertTrue(events[-1][2].get("show_alert"))

    async def test_refresh_idempotent_and_latest_changed_method_is_new_revision(self):
        first,doc=await self.publish()
        repeated,again=await self.publish()
        self.assertEqual(repeated.status,"ALREADY_PUBLISHED")
        self.assertEqual(repeated.version,1)
        self.assertEqual(again,doc)
        new_evidence=replace(
            self.review_evidence,
            method_reference="independent:reviewed-new-method-revision")
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1",
            reviewed_at=975.,evidence=new_evidence)
        latest=await publish_current_recovery_r02(self.app,"efb-70")
        self.assertEqual(len(latest),1)
        self.assertEqual(latest[0].status,"PUBLISHED")
        self.assertEqual(latest[0].version,2)
        lib=self.method_library()
        self.assertEqual(lib.versions(first.program_id),(1,2))
        self.assertEqual(lib.load(first.program_id,1),doc)
        self.assertEqual(lib.load(first.program_id,2)["stages"][1][
            "method_reference"],new_evidence.method_reference)
        page,buttons=browser_page(
            self.app._user_recipe_catalog,"efb-70",
            restrict_auto=True,
            current_auto={(first.program_id,2)})
        calls=[btn.callback_data for row in buttons.inline_keyboard
               for btn in row if btn.callback_data.startswith(
                   "v2_research_pick_id:")]
        self.assertIn("v2_research_pick_id:"+program_selection_token(
            first.program_id,2),calls)
        self.assertNotIn("v2_research_pick_id:"+program_selection_token(
            first.program_id,1),calls)

    async def test_independent_recovery_scopes_both_published_without_losing_one(self):
        from tests.test_d34_one_start_original_desulf_budget import (
            source_recipe,
        )
        second=source_recipe()
        second["version"]=2
        second["steps"][0]["params"]["voltage_v"]=16.2
        self.step_library.save(second)
        recipe2=self.step_library.load("nir_budgeted_desulf",2)
        updated=replace(
            self.review_evidence,
            method_reference="independent:reviewed-step-method-2",
            reviewed_budget=replace(
                self.plan,recipe_digest=recipe2.digest))
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:2",
            reviewed_at=975.,evidence=updated)
        published=await publish_current_recovery_r02(self.app,"efb-70")
        self.assertEqual(len(published),2)
        ids={item.program_id for item in published}
        self.assertEqual(len(ids),2)
        self.assertEqual({
            recovery_program_id("efb-70","step:nir_budgeted_desulf:1"),
            recovery_program_id("efb-70","step:nir_budgeted_desulf:2"),
        },ids)
        pin=self.method_library()
        for item in published:
            self.assertEqual(pin.load(item.program_id,1)["purpose"],
                             "recovery")
        repeats=await publish_current_recovery_r02(self.app,"efb-70")
        self.assertEqual({x.status for x in repeats},{"ALREADY_PUBLISHED"})
        page,buttons=browser_page(
            self.app._user_recipe_catalog,"efb-70",
            restrict_auto=True,
            current_auto={(x.program_id,x.version) for x in repeats})
        self.assertEqual(page.count("сохранено"),1)
        self.assertEqual(sum("Восстановление" in btn.text
            for row in buttons.inline_keyboard for btn in row),2)

    async def test_revoked_scope_not_republished_or_offered(self):
        first,_=await self.publish()
        stopped=replace(self.review_evidence,dangerous_defect=True)
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1",
            reviewed_at=990.,evidence=stopped)
        self.assertEqual(await publish_current_recovery_r02(
            self.app,"efb-70"),())
        body,buttons=browser_page(
            self.app._user_recipe_catalog,"efb-70",
            restrict_auto=True,current_auto=set())
        self.assertFalse(any("Восстановление" in btn.text
            for row in buttons.inline_keyboard for btn in row))
        self.assertEqual(self.method_library().versions(first.program_id),(1,))

    async def test_missing_physical_source_never_advertises_ready_recovery(self):
        self.app._research_desulf_budget_source=None
        self.assertEqual(await publish_current_recovery_r02(
            self.app,"efb-70"),())
        self.assertFalse((self.app._user_recipe_catalog.library.root/
            "_programs"/recovery_program_id(
                "efb-70","step:nir_budgeted_desulf:1")).exists())

    async def test_stale_battery_and_unrelated_battery_never_inherit_recovery(self):
        self.assertEqual(await publish_current_recovery_r02(
            self.app,"another-battery"),())
        await upsert_battery(BatteryIdentity(
            "efb-70",BatteryChemistry.EFB,70.,"Other","new-model"),
            updated_at=999.)
        self.assertEqual(await publish_current_recovery_r02(
            self.app,"efb-70"),())

    async def test_source_reviewed_budget_must_cover_actual_original_SET(self):
        # The registry can store a complete-looking independently reviewed
        # budget, but a smaller phase U bound cannot pay for the original
        # immutable 16.3 V Step. The original structural budget preflight
        # must block R02 in the catalogue, not merely later at START.
        smaller=replace(self.domain,max_voltage_v=16.0)
        scope=replace(self.plan.program,domain=smaller)
        phase=replace(self.plan.phases[0],limits=scope)
        tighter=replace(
            self.plan,program=scope,phases=(phase,))
        evidence=replace(
            self.review_evidence,
            desulfation_domain=smaller,reviewed_budget=tighter)
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1",
            reviewed_at=975.,evidence=evidence)
        self.assertEqual(await publish_current_recovery_r02(
            self.app,"efb-70"),())

    async def test_wrong_digest_blocks_publication_without_rewriting_recipe(self):
        corrupt=replace(
            self.review_evidence,
            method_reference="independent:different",
            reviewed_budget=replace(self.plan,recipe_digest="a"*64))
        await record_service_review(
            "efb-70",intent=ChargeIntent.RECOVERY,
            recipe_scope="step:nir_budgeted_desulf:1",
            reviewed_at=991.,evidence=corrupt)
        self.assertEqual(await publish_current_recovery_r02(
            self.app,"efb-70"),())
        self.assertEqual(self.step_library.versions("nir_budgeted_desulf"),(1,))


if __name__=="__main__":
    import unittest
    unittest.main()
