"""Exact-model FINISH decisions in real SQLite and current MAIN trace.

No unreviewed voltage/current or new actuator/stage owner.
"""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import AsyncMock,patch

import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,
    latest_service_review,
)
from pb_domain import BatteryIdentity,BatteryChemistry,ChargeIntent
from runtime.charge.evidence.manufacturer_finish_review import (
    FinishRequirement,ManufacturerFinishReview,finish_status,
    manufacturer_finish_from_document,
)
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)
from application.main_manufacturer_finish_source import inspect_main_manufacturer_finish


def review(requirement=FinishRequirement.MAIN_ONLY):
    return ManufacturerFinishReview("Synthetic Maker","Model-77",
        BatteryChemistry.CA_CA,"independent:manufacturer:manual:edition-5",
        requirement,"edition-5")


class ManufacturerFinishTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.temp=tempfile.TemporaryDirectory()
        self.old=database.DB_PATH
        database.DB_PATH=str(Path(self.temp.name)/"finish.db")
        await init_battery_registry()
        self.battery=BatteryIdentity("finish-battery",BatteryChemistry.CA_CA,
                                     72.,"Synthetic Maker","Model-77")
        await upsert_battery(self.battery,updated_at=100.)
        self.host=SimpleNamespace(
            _v2_intent=ChargeIntent.NORMAL,_v2_battery_id="finish-battery",
            battery_type="Ca/Ca",_native_recipe_session_selection=None)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.old
        self.temp.cleanup()

    async def record(self,requirement=FinishRequirement.MAIN_ONLY):
        return await record_service_review(
            self.battery.battery_id,intent=ChargeIntent.NORMAL,
            recipe_scope="default",reviewed_at=120.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,history_kind="unknown",
                dangerous_defect=None,manufacturer_finish_review=review(requirement)))

    def test_strict_exact_model_and_known_method_requirements(self):
        valid=review()
        self.assertTrue(valid.for_battery(self.battery))
        other=replace(self.battery,model="Different")
        self.assertFalse(valid.for_battery(other))
        for kw in (dict(manufacturer=""),dict(model=" Model-77"),
                   dict(evidence_reference=""),dict(method_revision=""),
                   dict(requirement="MAIN_ONLY"),dict(chemistry="Ca/Ca")):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                replace(valid,**kw)
        for document in (None,{},{"manufacturer":"Synthetic Maker"},
                         {**dict(manufacturer="M"),"extra":1}):
            with self.assertRaises((ValueError,TypeError)):
                manufacturer_finish_from_document(document)

    async def test_real_append_only_roundtrip_reused_for_exact_current_model(self):
        id1=await self.record()
        fetched=await latest_service_review(self.battery.battery_id)
        self.assertEqual(fetched.review_id,id1)
        self.assertEqual(fetched.evidence.manufacturer_finish_review,review())
        self.assertTrue(fetched.current)
        pending=await inspect_main_manufacturer_finish(self.host,
                                                        electrical_profile_complete=False)
        self.assertEqual(pending["status"],"MAIN_ENDPOINT_NOT_COMPLETE")
        self.assertFalse(pending["manufacturer_finish_complete"])
        finished=await inspect_main_manufacturer_finish(self.host,
                                                         electrical_profile_complete=True)
        self.assertEqual(finished["status"],"REVIEWED_MAIN_ONLY_ENDPOINT_OFF_PENDING")
        self.assertEqual(finished["review_id"],id1)
        self.assertFalse(finished["manufacturer_finish_complete"])
        self.assertFalse(finished["physical_off_proven"])
        self.assertFalse(finished["may_actuate"])
        self.assertFalse(finished["current_active_exposure_proven"])

    async def test_separate_finish_not_auto_executed_when_main_done(self):
        await self.record(FinishRequirement.SEPARATE_FINISH_REQUIRED)
        outcome=await inspect_main_manufacturer_finish(self.host,
                                                       electrical_profile_complete=True)
        self.assertEqual(outcome["status"],
                         "SEPARATE_FINISH_REQUIRES_INDEPENDENT_PROCEDURE")
        self.assertFalse(outcome["manufacturer_finish_complete"])
        self.assertFalse(outcome["may_actuate"])

    async def test_wrong_chemistry_stale_review_and_missing_source_unestablished(self):
        empty=await inspect_main_manufacturer_finish(self.host,
                                                      electrical_profile_complete=True)
        self.assertEqual(empty["status"],"MODEL_METHOD_UNESTABLISHED")
        await self.record()
        wrong=SimpleNamespace(**{**vars(self.host),"battery_type":"EFB"})
        mismatch=await inspect_main_manufacturer_finish(wrong,
                                                         electrical_profile_complete=True)
        self.assertEqual(mismatch["status"],"MODEL_METHOD_UNESTABLISHED")
        foreign=SimpleNamespace(**{**vars(self.host),"_v2_battery_id":"other"})
        self.assertEqual((await inspect_main_manufacturer_finish(
            foreign,electrical_profile_complete=True))["status"],"MODEL_METHOD_UNESTABLISHED")
        changed=replace(self.battery,model="Updated Model")
        await upsert_battery(changed,updated_at=200.)
        stale=await inspect_main_manufacturer_finish(self.host,
                                                      electrical_profile_complete=True)
        self.assertEqual(stale["status"],"MODEL_METHOD_UNESTABLISHED")

    async def test_legacy_normal_review_without_model_method_never_fabricates_finish(self):
        await record_service_review(
            self.battery.battery_id,intent=ChargeIntent.NORMAL,
            recipe_scope="default",reviewed_at=120.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=None))
        outcome=await inspect_main_manufacturer_finish(self.host,
                                                       electrical_profile_complete=True)
        self.assertEqual(outcome["status"],"MODEL_METHOD_UNESTABLISHED")
        self.assertFalse(outcome["manufacturer_finish_complete"])

    async def test_real_main_tick_projects_model_finish_without_new_output_commands(self):
        from charge_controller import ManagedChargeController
        from application.charge_session_tick import run_charge_session_tick
        from tests.test_charge_controller_authority import FixedRuntime, analysis_at
        from tests.test_d08_main_native_evidence import live
        host=ManagedChargeController(object())
        host.current_stage=host.STAGE_MAIN
        host.battery_type="Ca/Ca"
        host.ah_capacity=72
        host._v2_intent=ChargeIntent.NORMAL
        host._v2_target_voltage_v=14.7
        host.stage_start_time=1000
        host.total_start_time=1000
        host._last_known_output_on=True
        host._v2_runtime=FixedRuntime(analysis_at(14000,voltage=14.7,
                                    current=.2,current_min=.2,
                                    seconds_since_min=4*3600))
        payload={"status":"MAIN_ENDPOINT_NOT_COMPLETE",
                 "may_actuate":False,"manufacturer_finish_complete":False}
        with patch("application.charge_session_tick.time.time",return_value=14000),patch(
             "application.charge_session_tick.time.monotonic",return_value=131),patch(
             "application.main_manufacturer_finish_source.inspect_main_manufacturer_finish",
             new=AsyncMock(return_value=payload)) as inspected:
            actions=await run_charge_session_tick(host,14.7,.2,25.,True,1.,True,
                is_cc=False,native_live=live(130,iset=.2))
        endpoint=actions["recovery_shadow"]["trace_point"]["main_endpoint"]
        self.assertEqual(endpoint["model_finish"],payload)
        self.assertEqual(host.ui_support_snapshot()["main_endpoint"]["model_finish"],payload)
        self.assertFalse(endpoint["electrical_profile_complete"])
        inspected.assert_awaited_once_with(host,electrical_profile_complete=False)
        self.assertNotIn("turn_on",actions)
        self.assertNotIn("set_voltage",actions)
        self.assertNotIn("turn_off",actions)

    async def test_main_completion_receipt_includes_same_exact_model_source(self):
        from charge_controller import ManagedChargeController
        from application.charge_session_tick import run_charge_session_tick
        from tests.test_charge_controller_authority import FixedRuntime,analysis_at
        from tests.test_d08_main_native_evidence import live
        from runtime.charge.decisions import AuthorityAction,AuthorityDecision
        host=ManagedChargeController(object())
        host.current_stage=host.STAGE_MAIN
        host.battery_type="Ca/Ca"
        host.ah_capacity=72
        host._v2_intent=ChargeIntent.NORMAL
        host._v2_target_voltage_v=14.7
        host.stage_start_time=1000
        host.total_start_time=1000
        host._last_known_output_on=True
        host._v2_runtime=FixedRuntime(analysis_at(14000,voltage=14.7,
                                    current=.2,current_min=.2,
                                    seconds_since_min=4*3600))
        payload={"status":"SEPARATE_FINISH_REQUIRES_INDEPENDENT_PROCEDURE",
                 "may_actuate":False,"manufacturer_finish_complete":False}
        def stage_complete(host,**kwargs):
            kwargs["actions"]["service_followup"]={"next_step":"VERIFY_FUNCTION"}
            kwargs["actions"]["turn_off"]=True
            return AuthorityDecision(AuthorityAction.COMPLETE_NORMAL,
                                     "synthetic_accepted_main_complete")
        with patch("application.charge_session_tick.time.time",return_value=14000),patch(
             "application.charge_session_tick.time.monotonic",return_value=131),patch(
             "application.charge_session_tick.apply_charge_stage_authority",
             side_effect=stage_complete),patch(
             "application.main_endpoint_projection.project_main_endpoint",
             return_value={"status":"profile_complete",
                           "electrical_profile_complete":True}),patch(
             "application.main_manufacturer_finish_source.inspect_main_manufacturer_finish",
             new=AsyncMock(return_value=payload)):
            actions=await run_charge_session_tick(host,14.7,.2,25.,True,1.,True,
                is_cc=False,native_live=live(130,iset=.2))
        self.assertEqual(actions["service_followup"]["model_finish_review"],payload)
        self.assertEqual(actions["recovery_shadow"]["trace_point"][
            "main_endpoint"]["model_finish"],payload)
        self.assertTrue(actions["turn_off"])
        self.assertNotIn("turn_on",actions)
        self.assertNotIn("set_voltage",actions)

    async def test_model_main_only_changes_receipt_label_only_after_reviewed_completion(self):
        from runtime.charge.evidence.main_endpoint_assessment import MainEndpointStatus
        from application.charge_session_tick import run_charge_session_tick
        # Dedicated runtime path exercised in test_main_completion_receipt;
        # a fully approved MAIN-only result never becomes an actuator grant.
        from charge_controller import ManagedChargeController
        from tests.test_charge_controller_authority import FixedRuntime,analysis_at
        from tests.test_d08_main_native_evidence import live
        from runtime.charge.decisions import AuthorityAction,AuthorityDecision
        host=ManagedChargeController(object())
        host.current_stage=host.STAGE_MAIN
        host.battery_type="Ca/Ca"
        host.ah_capacity=72
        host._v2_intent=ChargeIntent.NORMAL
        host._v2_target_voltage_v=14.7
        host.stage_start_time=1000
        host.total_start_time=1000
        host._last_known_output_on=True
        host._v2_runtime=FixedRuntime(analysis_at(14000,voltage=14.7,
                                    current=.2,current_min=.2,
                                    seconds_since_min=4*3600))
        def stage_complete(host,**kwargs):
            kwargs["actions"]["service_followup"]={
                "manufacturer_finish":"MODEL_PROFILE_REQUIRED"}
            kwargs["actions"]["turn_off"]=True
            return AuthorityDecision(AuthorityAction.COMPLETE_NORMAL,"test")
        method={"status":"REVIEWED_MAIN_ONLY_ENDPOINT_OFF_PENDING",
                "manufacturer_finish_complete":True,"may_actuate":False}
        with patch("application.charge_session_tick.time.time",return_value=14000),patch(
             "application.charge_session_tick.time.monotonic",return_value=131),patch(
             "application.charge_session_tick.apply_charge_stage_authority",
             side_effect=stage_complete),patch(
             "application.main_endpoint_projection.project_main_endpoint",
             return_value={"status":"profile_complete",
                           "electrical_profile_complete":True}),patch(
             "application.main_manufacturer_finish_source.inspect_main_manufacturer_finish",
             new=AsyncMock(return_value=method)):
            actions=await run_charge_session_tick(host,14.7,.2,25.,True,1.,True,
                is_cc=False,native_live=live(130,iset=.2))
        self.assertEqual(actions["service_followup"]["manufacturer_finish"],
                         "REVIEWED_MAIN_ONLY_ENDPOINT_OFF_PENDING")
        self.assertTrue(actions["turn_off"])
        self.assertNotIn("turn_on",actions)
        self.assertNotIn("set_voltage",actions)

    async def test_native_selection_mismatch_does_not_impersonate_default_review(self):
        await self.record()
        from tests.test_d08_p11_review_source import P11ReviewedSourceTests
        fixture=P11ReviewedSourceTests();fixture.setUp()
        native=SimpleNamespace(**{**vars(self.host),
            "_native_recipe_session_selection":fixture.selection})
        failed=await inspect_main_manufacturer_finish(native,
                                                      electrical_profile_complete=True)
        self.assertEqual(failed["status"],"MODEL_METHOD_UNESTABLISHED")


if __name__=="__main__":
    unittest.main()
