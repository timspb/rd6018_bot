"""D34.45 source-qualified S02 test: original model, D18, REST, D11.

All physical signals are *virtual*. Original paired owner is the only load
writer. No production BW600/XH acceptance is inferred.
"""
from __future__ import annotations

from dataclasses import replace
from unittest.mock import patch,AsyncMock
from dataclasses import asdict

from pb_domain import ChargeIntent
from battery_registry import record_service_review
from runtime.charge.evidence.manufacturer_finish_review import FinishRequirement
from runtime.charge.evidence.service_assessment import ServiceReviewEvidence,FunctionalAssessment
from runtime.discharge.postcharge_rest import PostChargeRestMethod
from runtime.charge.programs.research_method_bindings import deserialize_reviewed_d18
from runtime.charge.programs.research_load_test_service_factory import (
    ReviewedLoadTestMethod,source_backed_load_test,load_test_program_id,
)
from application.research_load_test_service_publisher import publish_current_load_test
from application.research_service_program_publisher import publish_current_model_s01
from runtime.ui.telegram.research_program_catalog import (
    published_for_battery,program_selection_token,program_for_token,
)
from tests.test_d34_auto_service_publisher import S01PublishedModel
from tests.test_d34_original_load_test_function import reviewed_load_function_program
from tests.test_d34_single_start_paired_d18 import VirtualOriginalD18PairedOwner
from application.guard_execution_owner_lock import GuardExecutionOwnerLock
from application.start_transaction_service import start_profile_transactional_result
from application.main_post_off_rest_receipt import persist_normal_terminal_off_observation
from runtime.charge.runtime.normal_completion import complete_normal_charge
from tests.test_start_transaction_service import FakeMessage


class OriginalS02Catalog(S01PublishedModel):
    test_real_model_review_publishes_and_selects_original_full_finish=None
    test_main_only_revision_is_published_without_fake_factory_finish=None
    test_revision_on_changed_manufacturer_method_no_mutating_history=None
    test_uncertain_watchdog_ARM_never_triggers_second_ON=None

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.pending.intent=ChargeIntent.NORMAL
        self.model_review=replace(
            self.reviewed,requirement=FinishRequirement.MAIN_ONLY,program=None)
        await record_service_review(
            "efb-70",intent=ChargeIntent.NORMAL,recipe_scope="default",
            reviewed_at=965.,evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=False,
                defect_reference="independent:inspection",
                manufacturer_finish_review=self.model_review))
        self.model=await publish_current_model_s01(
            self.app._user_recipe_catalog,"efb-70")
        self.assertIn(self.model.status,("PUBLISHED","ALREADY_PUBLISHED"))
        self.app.execution_port._guard_owner_lock=GuardExecutionOwnerLock()
        self.paired=VirtualOriginalD18PairedOwner(self.app.execution_port)
        self.app._research_discharge_owner=self.paired
        template=reviewed_load_function_program()
        stage=next(s for s in template["stages"]
                   if s["id"]=="reviewed_load")
        method=deserialize_reviewed_d18(
            stage["method_profile"]["document"])
        gate=next(s for s in template["stages"]
                  if s["id"]=="before_desulf_review")
        criterion=gate["method_profile"]["document"]["load_test"]
        self.source=ReviewedLoadTestMethod(
            discharge=method,
            rest=PostChargeRestMethod(
                "independent:tested-use-postcharge-rest",2.,1.,.01),
            maximum_rest_s=25.,
            tested_use_reference=criterion["criterion_reference"],
            minimum_terminal_voltage_v=criterion[
                "minimum_terminal_voltage_v"],
            voltage_uncertainty_v=criterion["voltage_uncertainty_v"],
            independent_review_reference="independent:reviewed-D18-tested-use",
        )
        self.paired.reviewed_load_test_method=lambda battery:self.source

    async def publish_load(self):
        return await publish_current_load_test(
            self.app,"efb-70",self.model)

    async def test_source_publishes_immutable_original_model_load(self):
        first=await self.publish_load()
        self.assertEqual(first.status,"PUBLISHED")
        self.assertTrue(first.program_id.startswith("S02_reviewed_load_"))
        doc=self.research.load(first.program_id,first.version)
        self.assertEqual([x["operation"] for x in doc["stages"]],[
            "diagnostics","native","rest","bw_discharge",
            "analysis","disposition"])
        self.assertEqual(doc["bindings"]["reviewed_load"]["document"][
            "method_reference"],self.source.discharge.method_reference)
        self.assertEqual(doc["stages"][2]["working_s"],
                         self.source.rest.minimum_rest_s)
        self.assertEqual(doc["stages"][4]["method_profile"]["document"][
            "load_test"]["criterion_reference"],
            self.source.tested_use_reference)
        self.assertEqual((await self.publish_load()).status,
                         "ALREADY_PUBLISHED")
        self.assertEqual(self.research.versions(first.program_id),(1,))
        token=program_selection_token(first.program_id,1)
        self.assertEqual(program_for_token(
            self.app._user_recipe_catalog,"efb-70",token).program_id,
            first.program_id)

    async def test_without_accepted_original_load_owner_no_publication(self):
        self.paired.physical_acceptance_proven=False
        result=await self.publish_load()
        self.assertEqual(result.status,"NO_ACCEPTED_D18_LOAD_OWNER")

    async def test_method_change_creates_distinct_selection_not_stale_reuse(self):
        first=await self.publish_load()
        self.source=replace(self.source,
            tested_use_reference="independent:another-reviewed-use-case")
        changed=await self.publish_load()
        self.assertEqual(changed.status,"PUBLISHED")
        self.assertNotEqual(first.program_id,changed.program_id)
        self.assertEqual(self.research.versions(first.program_id),(1,))
        self.assertEqual(self.research.versions(changed.program_id),(1,))

    async def test_telegram_picks_original_normal_s02_and_rechecks_source(self):
        from types import SimpleNamespace
        from runtime.ui.telegram.charge import PendingStart
        from runtime.ui.telegram.start_recipe_selection_buttons import (
            install_start_recipe_selection_routes,
        )
        from tests.test_b863_recipe_selection_ingress import _Router
        result=await self.publish_load()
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
        await handler(call)
        self.assertEqual(pending[7].research_program_id,result.program_id)
        self.assertEqual(pending[7].intent,ChargeIntent.NORMAL)
        self.assertEqual(events[-1][0],"preview")
        self.assertIn("Режим START: normal",events[-1][1])
        self.assertEqual(events[-1][2]["reply_markup"],
                         ("start-preview","v2_battery_start"))
        self.source=replace(self.source,
            tested_use_reference="independent:changed-load-review")
        await handler(call)
        self.assertEqual(events[-1][0],"ack")
        self.assertTrue(events[-1][2].get("show_alert"))
        self.assertEqual(pending[7].research_program_id,result.program_id)

    async def test_original_start_and_one_native_enable(self):
        publication=await self.publish_load()
        self.pending.research_program_id=publication.program_id
        self.pending.research_program_version=publication.version
        started=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(started.started,started)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        self.assertIn("native_main",(
            await self.finish_tick(100.,output=False)).get("log_event",""))
        enabled=await self.finish_tick(101.,output=False)
        self.assertNotIn("RESEARCH_STOP",enabled.get("log_event",""))
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),1)
        self.assertEqual(host._v2_trace_session_id,sid)

    async def test_original_native_off_rest_d18_load_and_function(self):
        publication=await self.publish_load()
        self.pending.research_program_id=publication.program_id
        self.pending.research_program_version=publication.version
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.finish_tick(100.,output=False)
        await self.finish_tick(101.,output=False)
        complete_normal_charge(
            host,actions={},now=self.wall_base+110.,
            voltage=14.7,current=.7,temp=25.,ah=.08,
            reason="original-model-complete-before-reviewed-LOAD_TEST")
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:before-source-load",
            observed_at_s=self.wall_base+112.,session_file=self.session_file))
        self.assertIn("native_main -> preload_rest",(
            await self.finish_tick(113.,output=False)).get("log_event",""))
        await self.finish_tick(114.,output=False)
        moved=await self.finish_tick(116.,output=False)
        self.assertIn("preload_rest -> reviewed_load",moved.get("log_event",""))
        for t in range(117,230,5):
            result=await self.finish_tick(float(t),output=False)
            self.assertNotIn("RESEARCH_STOP",result.get("log_event",""))
            if "reviewed_load -> load_function" in result.get("log_event",""):
                break
        self.assertIn("reviewed_load -> load_function",result.get("log_event",""))
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertEqual(host._v2_trace_session_id,sid)
        active=next(e for e in host._research_sequence_cursor.research_stage_history
                    if e["stage"]=="reviewed_load")
        self.assertEqual(active["observed"]["discharge"]["finalized_result"],
                         "PARTIAL")
        self.assertTrue(active["observed"]["discharge"]["off_proven"])
        decision=await self.finish_tick(float(t)+1.,output=False)
        self.assertNotIn("RESEARCH_STOP",decision.get("log_event",""))
        for dt in (4.,8.,12.):
            decision=await self.finish_tick(float(t)+dt,output=False)
            if "load_function -> disposition" in decision.get("log_event",""):
                break
        self.assertIn("load_function -> disposition",
                      decision.get("log_event",""))
        observed=host._research_sequence_cursor.research_stage_history[-1][
            "observed"]["post_normal_function"]
        self.assertEqual(observed["load_test_evidence"]["outcome"],
                         "GOAL_REACHED")
        self.assertEqual(observed["load_test_evidence"]["tested_use_reference"],
                         self.source.tested_use_reference)
        self.assertTrue(observed["load_test_evidence"][
            "physical_load_off_reference"])
        self.assertEqual(sum(a[0]=="enable" for a in
                             self.app.execution_port.physical),1)

if __name__=="__main__":
    import unittest
    unittest.main()
