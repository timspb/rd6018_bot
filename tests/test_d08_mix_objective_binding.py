"""D08 flooded MIX purpose reaches the existing MAIN owner via real SQLite.

The review is documentary purpose, not numerical MIX authorization. No real
actuation or revision mutation in running charging equipment.
"""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import tempfile
import unittest

import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,
)
from pb_domain import ChargeIntent,BatteryChemistry
from runtime.charge.evidence.service_assessment import MixObjective,SessionServiceReview
from runtime.charge.decisions import AuthorityAction,AuthorityDecision
from runtime.charge.evidence.first_stage import FirstStageAssessment,FirstStageState
from runtime.charge.strategy.main_authority import decide_main_transition
from application.mix_objective_binding import read_bound_mix_objective
from recovery_policy import RecoveryDecision
from tests.test_d08_p11_review_source import P11ReviewedSourceTests


class MixBindingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        fixture=P11ReviewedSourceTests();fixture.setUp()
        self.record=fixture.record
        self.selection=fixture.selection
        self.root=tempfile.TemporaryDirectory()
        await database.close_db()
        self.original_db=database.DB_PATH
        database.DB_PATH=str(Path(self.root.name)/"battery.db")
        await init_battery_registry()
        await upsert_battery(self.record.identity,updated_at=100.)
        self.objective=MixObjective("EFB","review:independent-stratification-evidence",
                                    True,True,True)
        self.evidence=replace(self.record.evidence,
            desulfation_domain=None, reviewed_budget=None,
            p11_diagnostic_off_reference="",mix_objective=self.objective)
        self.revision=await record_service_review("battery",
            intent=ChargeIntent.RECOVERY,recipe_scope="native:reviewed:1",
            evidence=self.evidence,reviewed_at=101.)
        self.host=SimpleNamespace(
            _service_review_binding=SessionServiceReview(self.revision,"session-a",
                "battery","recovery","native:reviewed:1"),
            _native_recipe_session_selection=self.selection,
            _v2_trace_session_id="session-a",_v2_battery_id="battery",
            _v2_intent=ChargeIntent.RECOVERY,
            battery_type="EFB",ah_capacity=72.,
        )

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.original_db
        self.root.cleanup()

    async def test_real_review_roundtrip_supplies_owner_not_numeric_recipe(self):
        self.assertEqual(await read_bound_mix_objective(self.host),self.objective)
        tail=FirstStageAssessment(FirstStageState.TAIL_READY,.003,.3,.004,
                                   True,"native comparable CV tail")
        owner=decide_main_transition(profile="EFB",intent=ChargeIntent.RECOVERY,
            first_stage=tail,policy_decision=RecoveryDecision.CONTINUE,
            seconds_since_current_min=120.,required_tail_hold_s=60.,
            mix_objective=await read_bound_mix_objective(self.host))
        self.assertEqual(owner.action,AuthorityAction.ENTER_MIX)
        self.assertEqual(owner.reason,
            "main_tail_hold_complete_independent_mix_objective")
        # Same policy with no documented purpose does NOT enable MIX.
        without=decide_main_transition(profile="EFB",intent=ChargeIntent.RECOVERY,
            first_stage=tail,policy_decision=RecoveryDecision.CONTINUE,
            seconds_since_current_min=120.,required_tail_hold_s=60.,
            mix_objective=None)
        self.assertEqual(without.action,AuthorityAction.STOP_AND_DIAGNOSE)

    async def test_equalization_or_finish_purpose_is_not_mixing_authority(self):
        from runtime.charge.evidence.service_assessment import MixPurpose
        from battery_registry import latest_service_review
        for index,purpose in enumerate((MixPurpose.EQUALIZATION,MixPurpose.FINISH)):
            with self.subTest(purpose=purpose):
                evidence=replace(self.evidence,mix_objective=replace(
                    self.objective,purpose=purpose))
                revision=await record_service_review("battery",
                    intent=ChargeIntent.RECOVERY,recipe_scope="native:reviewed:1",
                    evidence=evidence,reviewed_at=105.+index)
                host=replace_host(self.host,_service_review_binding=replace(
                    self.host._service_review_binding,review_id=revision))
                self.assertIsNone(await read_bound_mix_objective(host))
                restored=await latest_service_review("battery")
                self.assertEqual(restored.evidence.mix_objective.purpose,purpose)
        with self.assertRaises(ValueError):
            replace(self.objective,purpose="FREE_FOR_ALL")

    async def test_actual_main_tick_routes_registered_objective_to_stage_owner(self):
        from charge_controller import ManagedChargeController
        from application.charge_session_tick import run_charge_session_tick
        from tests.test_charge_controller_authority import FixedRuntime,analysis_at
        from tests.test_d08_main_native_evidence import live
        host=ManagedChargeController(object())
        host.current_stage=host.STAGE_MAIN
        host.battery_type="EFB"
        host.ah_capacity=72.
        host._v2_intent=ChargeIntent.RECOVERY
        host._v2_target_voltage_v=14.7
        host._v2_trace_session_id="session-a"
        host._v2_battery_id="battery"
        host._service_review_binding=self.host._service_review_binding
        host._native_recipe_session_selection=self.selection
        host.stage_start_time=1000.
        host.total_start_time=1000.
        host._last_known_output_on=True
        # No canonical production session file writes in isolated owner test.
        host._save_session=lambda *args,**kwargs: None
        host._v2_runtime=FixedRuntime(analysis_at(14000.,voltage=14.7,
            current=.2,current_min=.2,seconds_since_min=7200.))
        calls=[]
        def owner(*args,**kwargs):
            calls.append(kwargs.get("mix_objective"))
            return AuthorityDecision(AuthorityAction.CONTINUE,"synthetic-owner")
        with patch("application.charge_session_tick.apply_charge_stage_authority",
                   side_effect=owner),patch(
                   "application.charge_session_tick.time.time",return_value=14000.),patch(
                   "application.charge_session_tick.time.monotonic",return_value=131.):
            await run_charge_session_tick(host,14.7,.2,25.,True,1.,True,
                is_cc=False,native_live=live(130.,iset=.7))
        self.assertEqual(calls,[self.objective])

    async def test_stale_review_wrong_battery_or_recipe_never_supplies_mix(self):
        self.assertIsNone(await read_bound_mix_objective(replace_host(
            self.host,_v2_battery_id="previous-battery")))
        self.assertIsNone(await read_bound_mix_objective(replace_host(
            self.host,battery_type="AGM")))
        self.assertIsNone(await read_bound_mix_objective(replace_host(
            self.host,ah_capacity=70.)))
        self.assertIsNone(await read_bound_mix_objective(replace_host(
            self.host,_service_review_binding=replace(
                self.host._service_review_binding,review_id=999))))
        self.assertIsNone(await read_bound_mix_objective(replace_host(
            self.host,_native_recipe_session_selection=None)))
        await record_service_review("battery",intent=ChargeIntent.RECOVERY,
            recipe_scope="native:reviewed:1",evidence=self.evidence,reviewed_at=102.)
        self.assertIsNone(await read_bound_mix_objective(self.host))

    async def test_reject_normal_or_wrong_chemistry_review_with_mix(self):
        with self.assertRaisesRegex(ValueError,"requires_recovery_or_conditioning"):
            await record_service_review("battery",intent=ChargeIntent.NORMAL,
                recipe_scope="native:reviewed:1",evidence=self.evidence,reviewed_at=103.)
        with self.assertRaises(ValueError):
            replace(self.evidence,mix_objective=MixObjective(
                "AGM","unsupported:gas-mix",True,True,True))


def replace_host(host,**kwargs):
    return SimpleNamespace(**{**vars(host),**kwargs})


if __name__=="__main__":
    unittest.main()
