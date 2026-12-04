"""D34.36 7 positive virtual D01 -> ORIGINAL D18 decision/use routes.

Real original SQLite, human source reviews and existing Telegram callback path.
No physical node104/ESP, no BW600/XH acceptance simulation.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import tempfile
import time
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,
)
from battery_diagnostics_store import (
    init_battery_diagnostics_store,record_specific_gravity,
    record_dynamic_loop_probe,
)
from battery_diagnostics_d01_store import (
    latest_passive_rd_d01,
)
from battery_diagnostics import SpecificGravityMeasurement,DynamicLoopProbe
from pb_domain import (
    BatteryChemistry,BatteryIdentity,BatteryLifecycle,ChargeIntent,
)
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment,ServiceReviewEvidence,ServiceStrategy,
)
from runtime.charge.evidence.passive_rd_d01 import (
    compare_passive_rd_d01,
)
from runtime.ui.telegram.charge import CHARGE_CALLBACK_DATA
from application.passive_rd_d01 import observe_operator_passive_d01
from application.d01_d18_action_projection import (
    project_existing_d01_d18_action,
)
from runtime.ui.telegram.passive_rd_d01_report import (
    format_passive_rd_d01,format_d01_d18_followup,
)
from runtime.ui.telegram.start_recipe_selection_buttons import (
    install_start_recipe_selection_routes,
)
from tests.test_b863_recipe_selection_ingress import _Router
from tests.test_d34_operator_passive_d01 import native_rd,OriginalReadSource


class D01OriginalD18Practical(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.original_db=database.DB_PATH
        self.temp=tempfile.TemporaryDirectory()
        database.DB_PATH=str(Path(self.temp.name)/"d36.sqlite")
        await init_battery_registry()
        await init_battery_diagnostics_store()
        self.battery=BatteryIdentity(
            "virtual-d36",BatteryChemistry.EFB,70.,"Virtual Maker","V-EFB")
        await upsert_battery(
            self.battery,BatteryLifecycle(),updated_at=100.)
        self.source=OriginalReadSource(native_rd(stamp=100.))
        self.app=SimpleNamespace(hass=self.source)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.original_db
        self.temp.cleanup()

    async def sample(self,*,stamp,wall,**kwargs):
        self.source.live=native_rd(stamp=stamp,**kwargs)
        return await observe_operator_passive_d01(
            self.app,self.battery.battery_id,
            now_monotonic=stamp+.1,measured_at_s=wall)

    async def review(self,*,function=FunctionalAssessment.UNKNOWN,
                     needed=None,danger=False,history_kind="unknown",
                     fn_ref="",history_ref=""):
        evidence=ServiceReviewEvidence(
            function=function,history_kind=history_kind,
            dangerous_defect=danger,
            defect_reference="independent:physical-inspection",
            function_reference=fn_ref,
            ordinary_charge_needed=needed,
            charge_need_reference="independent:charge-need" if needed is not None else "",
            history_reference=(
                history_ref or
                "independent:ordinary-charge-protocol" if
                history_kind!="unknown" else ""))
        return await record_service_review(
            self.battery.battery_id,intent=ChargeIntent.NORMAL,
            recipe_scope="default",reviewed_at=500.,evidence=evidence)

    async def decide(self,**kwargs):
        return await project_existing_d01_d18_action(
            app=self.app,battery_id=self.battery.battery_id,**kwargs)

    async def test_01_new_native_measurement_saved_and_used_in_original_d18(self):
        measurement=await self.sample(stamp=100.,wall=100000.)
        self.assertEqual(measurement.status,"MEASURED_RD_OUTPUT_OFF")
        self.assertEqual(measurement.source_record_id,1)
        result=await self.decide(current_d01=measurement.sample)
        self.assertEqual(result.decision.observation.voltage_v,12.6)
        self.assertTrue(result.decision.observation.fresh)
        self.assertIn("original_native_rd_d01_history_recorded",result.evidence)
        self.assertEqual(result.action,"CHECK_CHARGE_NEED")
        self.assertIn("/battery_need",format_d01_d18_followup(result))
        self.assertEqual(self.source.commands,[])

    async def test_02_duplicate_click_same_hardware_sample_has_no_2nd_point_or_delta(self):
        original=await self.sample(stamp=100.,wall=100000.)
        reused=await self.sample(stamp=100.,wall=103600.,voltage=12.60)
        self.assertEqual(reused.status,"REUSED_NATIVE_SAMPLE")
        self.assertEqual(reused.source_record_id,original.source_record_id)
        self.assertEqual(reused.comparison.status,"SAME_NATIVE_VOLTAGE_SAMPLE")
        self.assertIsNone(reused.comparison.elapsed_s)
        from database import get_db
        db=await get_db()
        async with db.execute(
            "SELECT count(*) FROM battery_d01_passive_rd") as cur:
            count=(await cur.fetchone())[0]
        self.assertEqual(count,1)
        self.assertIn("Новая точка не создана",format_passive_rd_d01(reused))

    async def test_03_real_native_hardware_interval_not_click_elapsed(self):
        await self.sample(stamp=100.,wall=100000.)
        second=await self.sample(
            stamp=220.,wall=103600.,voltage=12.55,temperature=25.2)
        self.assertEqual(second.comparison.status,
                         "MEASURED_RD_OFF_DELTA_ONLY")
        self.assertEqual(second.comparison.elapsed_s,120.)
        self.assertAlmostEqual(second.comparison.delta_v,-.05)
        self.assertAlmostEqual(second.comparison.delta_temp_c,1.2)
        self.assertIn("0.03 ч",format_passive_rd_d01(second))

    async def test_04_restart_generation_source_and_wall_clock_cannot_fake_trend(self):
        previous=(await self.sample(stamp=100.,wall=100000.)).sample
        gen=(await self.sample(stamp=200.,wall=101000.,gen=3)).sample
        self.assertEqual(compare_passive_rd_d01(previous,gen).status,
                         "NATIVE_GENERATION_CHANGED")
        self.assertIsNone(compare_passive_rd_d01(previous,gen).delta_v)
        import runtime.charge.evidence.passive_rd_d01 as provenance
        with patch.object(provenance,"_PROCESS_EPOCH","synthetic-new-process"):
            changed=(await self.sample(stamp=300.,wall=102000.,gen=3))
        self.assertEqual(changed.comparison.status,
                         "PROCESS_CLOCK_EPOCH_CHANGED")
        self.assertIsNone(changed.comparison.elapsed_s)
        # Native source key changed while connection generation remains
        # the same; it cannot be projected as the same measurement channel.
        self.source.live=native_rd(stamp=400.,gen=3)
        self.source.live["_meta"]["battery_voltage"]["key"]=29
        different=await observe_operator_passive_d01(
            self.app,self.battery.battery_id,
            now_monotonic=400.1,measured_at_s=103000.)
        self.assertEqual(different.comparison.status,
                         "NATIVE_SOURCE_CHANGED")
        self.assertIsNone(different.comparison.delta_v)
        # Identical voltage callback across a process restart remains the
        # SAME sample key; do not generate a second row.
        with patch.object(provenance,"_PROCESS_EPOCH","next-restart"):
            self.source.live=native_rd(stamp=400.,gen=3)
            self.source.live["_meta"]["battery_voltage"]["key"]=29
            same=await observe_operator_passive_d01(
                self.app,self.battery.battery_id,
                now_monotonic=400.1,measured_at_s=103600.)
        self.assertEqual(same.status,"REUSED_NATIVE_SAMPLE")

    async def test_05_existing_history_no_compulsory_native_d01(self):
        await self.sample(stamp=100.,wall=100000.)
        await record_specific_gravity(
            SpecificGravityMeasurement.from_iterable(
                battery_id=self.battery.battery_id,
                measured_at=100001.,temperature_c=24.,
                cells=(1.25,1.25,1.25,1.25,1.24,1.19),
                source="manual",context="post_rest"))
        await record_dynamic_loop_probe(DynamicLoopProbe(
            battery_id=self.battery.battery_id,measured_at=100002.,
            stage="already_reviewed_step",
            baseline_voltage_v=12.6,baseline_current_a=0.1,
            stepped_voltage_v=12.62,stepped_current_a=1.1,
            connection_id="terminal-setup-A"))
        count=self.source.read_count
        result=await self.decide()
        self.assertEqual(self.source.read_count,count)
        self.assertFalse(result.decision.observation.fresh)
        self.assertEqual(result.decision.observation.voltage_v,12.6)
        self.assertIn("battery_specific_gravity_history_recorded",result.evidence)
        self.assertIn("original_sg_cell_imbalance_requires_verification",
                      result.evidence)
        self.assertIn("original_dynamic_loop_probe_recorded_not_battery_R",
                      result.evidence)
        self.assertEqual(result.action,"SG_VERIFICATION")
        self.assertNotIn("SOH",result.explanation)

    async def test_06_reviewed_charge_need_selects_existing_normal_route_without_d01(self):
        await self.review(needed=True)
        result=await self.decide()
        self.assertIs(result.decision.strategy,ServiceStrategy.ORDINARY_CHARGE)
        self.assertEqual(result.action,"NORMAL_PROFILE")
        self.assertEqual(result.action_callback,CHARGE_CALLBACK_DATA)
        self.assertEqual(self.source.read_count,0)
        self.assertIsNone(await latest_passive_rd_d01(self.battery.battery_id))

    async def test_07_adequate_function_finishes_without_charge_or_recovery(self):
        await self.review(
            function=FunctionalAssessment.ADEQUATE,needed=False,
            history_kind="ordinary_charge",fn_ref="independent:starter-test")
        result=await self.decide()
        self.assertIs(result.decision.strategy,ServiceStrategy.USE)
        self.assertEqual(result.action,"USE_OR_MONITOR")
        self.assertIsNone(result.action_callback)
        self.assertNotIn("DESULF",result.explanation)
        self.assertEqual(self.source.read_count,0)

    async def test_08_confirmed_loss_guides_targeted_passive_retention(self):
        await self.review(
            needed=False,history_kind="confirmed_loss",
            history_ref="independent:charge-retention-loss")
        result=await self.decide()
        self.assertEqual(result.action,"TARGETED_RETENTION_OBSERVATION")
        self.assertEqual(result.action_callback,"v2_d01_observe")
        self.assertIn("внешней нагрузке",result.question)
        self.assertIsNone(result.decision.comparison_gain_interval)

    async def test_09_without_functional_evidence_use_real_manual_function_route(self):
        await self.review(needed=False)
        result=await self.decide()
        self.assertEqual(result.action,"MEASURE_USEFUL_FUNCTION")
        self.assertIn("/service_assess",result.explanation)
        self.assertIn("/battery_pair",result.explanation)
        self.assertEqual(self.source.read_count,0)

    async def test_10_danger_stops_route_and_leaves_no_program_selection(self):
        await self.review(danger=True)
        result=await self.decide()
        self.assertIs(result.decision.strategy,ServiceStrategy.STOP)
        self.assertEqual(result.action,"STOP_SAFETY")
        self.assertIsNone(result.action_callback)
        self.assertEqual(self.source.read_count,0)
        self.assertIn("не аппаратный допуск",format_d01_d18_followup(result))

    async def test_11_telegram_old_repeat_button_cannot_follow_new_battery(self):
        self.app.router=_Router()
        async def allowed(call): return True
        self.app._check_chat_and_respond=allowed
        self.app._user_recipe_catalog=None
        pending=SimpleNamespace(battery_id=self.battery.battery_id)
        selected={7:pending}
        sent=[]
        async def ack(call,*args,**kwargs):
            sent.append(("ack",args,kwargs))
        async def answer(call,text,**kwargs):
            sent.append(("answer",text,kwargs))
        install_start_recipe_selection_routes(
            self.app,pending_start=selected,acknowledge=ack,
            answer=answer,preview_keyboard=lambda cb:cb)
        from runtime.ui.telegram.d01_context import d01_battery_token
        call=SimpleNamespace(
            data="v2_d01_begin:"+d01_battery_token(
                self.battery.battery_id),
            from_user=SimpleNamespace(id=7))
        self.source.live=native_rd(stamp=time.monotonic())
        handler=self.app.router.handlers["pick_research_program_handler"]
        await handler(call)
        self.assertEqual(sent[-1][0],"answer")
        buttons=sent[-1][2]["reply_markup"].inline_keyboard
        repeat=next(b.callback_data for row in buttons for b in row
                    if b.callback_data.startswith("v2_d01_repeat:"))
        assessed=next(b.callback_data for row in buttons for b in row
                      if b.callback_data.startswith("v2_d01_decide:"))
        self.assertEqual(self.source.read_count,1)
        # History-only D18 MUST NOT query a new Native sample.
        call.data=assessed
        await handler(call)
        self.assertEqual(self.source.read_count,1)
        self.assertEqual(sent[-1][0],"answer")
        # A previous message must not silently retarget to another battery.
        other=BatteryIdentity(
            "other-d36",BatteryChemistry.AGM,70.,"Other","Model")
        await upsert_battery(other,updated_at=200.)
        selected[7]=SimpleNamespace(battery_id="other-d36")
        call.data=repeat
        await handler(call)
        self.assertEqual(self.source.read_count,1)
        self.assertEqual(sent[-1][0],"ack")
        self.assertTrue(sent[-1][2].get("show_alert"))
        self.assertEqual(self.source.commands,[])

    async def test_13_worsened_outcome_suppresses_previously_admitted_recovery(self):
        initial=(await self.decide()).decision
        from runtime.charge.evidence.post_service_recommendation import ServiceNextAction
        previous=replace(
            initial,strategy=ServiceStrategy.RECOVERY_REVIEW,
            post_service_next_action=ServiceNextAction.STOP_METHOD_AND_REVIEW.value)
        with patch("application.d01_d18_action_projection.load_initial_service_assessment",
                   return_value=previous):
            result=await self.decide()
        self.assertEqual(result.action,"REVIEW_PREVIOUS_METHOD")
        self.assertIsNone(result.action_callback)
        self.assertEqual(result.method_options,())

    async def test_14_noncomparable_outcome_is_not_no_effect(self):
        initial=(await self.decide()).decision
        from runtime.charge.evidence.post_service_recommendation import ServiceNextAction
        previous=replace(
            initial,strategy=ServiceStrategy.RECOVERY_REVIEW,
            post_service_next_action=ServiceNextAction.REPEAT_MATCHED_MEASUREMENT.value)
        with patch("application.d01_d18_action_projection.load_initial_service_assessment",
                   return_value=previous):
            result=await self.decide()
        self.assertEqual(result.action,"REPEAT_COMPARABLE_FUNCTION")
        self.assertIn("НЕ доказано",result.explanation)
        self.assertIsNone(result.action_callback)

    async def test_15_multiple_reviewed_r02_are_options_not_first_wins(self):
        from application.research_service_program_publisher import ServicePublication
        initial=(await self.decide()).decision
        previous=replace(initial,strategy=ServiceStrategy.RECOVERY_REVIEW)
        variants=(ServicePublication("PUBLISHED","R02_reviewed_step_one",1),
                  ServicePublication("PUBLISHED","R02_reviewed_step_two",1))
        with patch("application.d01_d18_action_projection.load_initial_service_assessment",
                   return_value=previous), patch(
                       "application.research_reviewed_recovery_publisher.publish_current_recovery_r02",
                       return_value=variants):
            result=await self.decide()
        self.assertEqual(result.action,"REVIEWED_RECOVERY_OPTIONS")
        self.assertEqual(len(result.method_options),2)
        self.assertIsNone(result.action_callback)
        self.assertNotEqual(result.method_options[0][0],
                            result.method_options[1][0])

    async def test_19_real_d11_matched_loss_controls_d18_followup(self):
        from runtime.charge.evidence.functional_comparison import (
            FunctionalMeasurement,FunctionalMetric,ReviewedFunctionalComparison)
        battery_id=self.battery.battery_id
        def measured(value,stamp,ref):
            return FunctionalMeasurement(
                battery_id=battery_id,
                metric=FunctionalMetric.AVAILABLE_CAPACITY_AH,
                value=value,uncertainty=1.,measured_at_s=stamp,
                evidence_reference=ref,method_reference="C20:identical",
                preparation_protocol_reference="same-charge-rest",
                temperature_c=25.,protocol_qualified=True,
                capacity_preparation_reviewed=True,
                charge_preparation_reference="charge:"+ref,
                rest_preparation_reference="rest:"+ref,
                preparation_completed_at_s=stamp-100.)
        pair=ReviewedFunctionalComparison(
            before=measured(40.,1000.,"before"),
            after=measured(35.,3000.,"after"),
            treatment_completed_at_s=2000.,
            treatment_reference="original:service:treated",
            review_reference="independent:matched-function",
            minimum_meaningful_gain=3.,required_usable_value=45.,
            max_temperature_difference_c=2.)
        evidence=ServiceReviewEvidence(
            function=FunctionalAssessment.INSUFFICIENT,
            function_reference="independent:post-function",
            history_kind="ordinary_charge",
            history_reference="independent:completed-normal",
            dangerous_defect=False,
            defect_reference="inspection:normal",
            ordinary_charge_needed=False,
            charge_need_reference="independent:no-charge-need",
            functional_comparison=pair)
        await record_service_review(
            battery_id,intent=ChargeIntent.NORMAL,recipe_scope="default",
            reviewed_at=4000.,evidence=evidence)
        sample=await self.sample(stamp=100.,wall=100000.)
        result=await self.decide(current_d01=sample.sample)
        self.assertEqual(result.decision.comparison_effect,"WORSENED")
        self.assertEqual(result.action,"REVIEW_PREVIOUS_METHOD")
        self.assertIsNone(result.action_callback)
        self.assertIn("qualified_functional_pair_recorded",result.evidence)

    async def test_16_physical_replacement_cannot_inherit_sg_probe_or_d01(self):
        from battery_diagnostics_store import (
            list_specific_gravity,list_dynamic_loop_probes)
        await self.sample(stamp=100.,wall=100000.)
        sg=SpecificGravityMeasurement.from_iterable(
            battery_id=self.battery.battery_id,measured_at=100001.,
            cells=(1.25,)*6,source="manual",context="before_replacement")
        await record_specific_gravity(sg)
        await record_dynamic_loop_probe(DynamicLoopProbe(
            battery_id=self.battery.battery_id,measured_at=100002.,
            stage="before_replacement",baseline_voltage_v=12.6,
            baseline_current_a=.1,stepped_voltage_v=12.62,
            stepped_current_a=1.1))
        from battery_registry import get_battery
        before=await get_battery(self.battery.battery_id)
        await upsert_battery(self.battery,updated_at=101.,
                             replace_instance=True)
        after=await get_battery(self.battery.battery_id)
        self.assertNotEqual(before.instance_id,after.instance_id)
        self.assertEqual(await list_specific_gravity(self.battery.battery_id),[])
        self.assertEqual(await list_dynamic_loop_probes(self.battery.battery_id),[])
        self.assertIsNone(await latest_passive_rd_d01(self.battery.battery_id))
        from database import get_db
        db=await get_db()
        for table in ("battery_specific_gravity",
                      "battery_dynamic_loop_probes","battery_d01_passive_rd"):
            async with db.execute("SELECT COUNT(*) FROM "+table) as cur:
                self.assertEqual((await cur.fetchone())[0],1)

    async def test_17_card_refinement_preserves_instance_and_history(self):
        from battery_registry import get_battery
        from battery_diagnostics_store import list_specific_gravity
        await self.sample(stamp=100.,wall=100000.)
        await record_specific_gravity(
            SpecificGravityMeasurement.from_iterable(
                battery_id=self.battery.battery_id,measured_at=100001.,
                cells=(1.25,)*6,source="manual",context="card_refinement"))
        before=await get_battery(self.battery.battery_id)
        await upsert_battery(self.battery,updated_at=200.)
        after=await get_battery(self.battery.battery_id)
        self.assertEqual(before.instance_id,after.instance_id)
        self.assertNotEqual(before.registry_snapshot,after.registry_snapshot)
        self.assertEqual(len(await list_specific_gravity(self.battery.battery_id)),1)
        self.assertIsNotNone(await latest_passive_rd_d01(self.battery.battery_id))

    async def test_18_legacy_unattributed_sg_is_retained_but_not_current(self):
        from battery_diagnostics_store import list_specific_gravity
        from database import get_db
        db=await get_db()
        await db.execute(
            "INSERT INTO battery_specific_gravity "
            "(battery_id,measured_at,source,cell_1) VALUES (?,?,?,?)",
            (self.battery.battery_id,100.,"legacy",1.24))
        await db.commit()
        self.assertEqual(await list_specific_gravity(self.battery.battery_id),[])
        async with db.execute("SELECT COUNT(*) FROM battery_specific_gravity") as cur:
            self.assertEqual((await cur.fetchone())[0],1)


class D01ReviewedOriginalR02(IsolatedAsyncioTestCase):
    async def test_12_insufficient_after_normal_can_select_only_original_reviewed_r02(self):
        from tests.test_d34_one_start_original_desulf_budget import (
            OriginalDesulfOneStart,
        )
        specimen=OriginalDesulfOneStart(
            "test_source_published_exact_recovery_step_and_review")
        await specimen.asyncSetUp()
        try:
            result=await project_existing_d01_d18_action(
                app=specimen.app,battery_id="efb-70")
            self.assertIs(result.decision.strategy,
                          ServiceStrategy.RECOVERY_REVIEW)
            self.assertEqual(result.action,"REVIEWED_RECOVERY")
            self.assertTrue(
                result.action_callback.startswith("v2_research_pick_id:"))
            self.assertIn("не запускает DESULF",result.explanation)
            self.assertEqual(specimen.app.execution_port.physical,[])
        finally:
            await specimen.asyncTearDown()


if __name__=="__main__":
    import unittest
    unittest.main()
