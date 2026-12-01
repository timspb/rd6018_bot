"""Finite model-specific FINISH profile: no synthetic values admitted for hardware."""
from dataclasses import asdict,replace
from pathlib import Path
import tempfile
import unittest

import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,
    latest_service_review,
)
from pb_domain import ChargeIntent
from runtime.charge.strategy.manufacturer_finish_program import (
    FinishProgram,FinishObservation,FinishDisposition,decide_finish,
    finish_program_from_document,
)
from runtime.charge.evidence.manufacturer_finish_review import (
    FinishRequirement,manufacturer_finish_from_document,
)
from tests.test_d08_manufacturer_finish_review import review,ManufacturerFinishTests
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)


def program():
    # Entirely fictional envelope, never a setting for real batteries.
    return FinishProgram(
        source_reference="independent:manufacturer:manual:edition-5",
        voltage_setpoint_v=14.0,current_setpoint_a=.5,
        voltage_upper_v=14.5,current_upper_a=.6,
        battery_temp_upper_c=35.,
        max_wall_s=3600.,max_possible_on_s=3000.,
        max_charge_ah=.5,max_charge_wh=7.,
        endpoint_current_upper_a=.25,endpoint_hold_s=300.,
        endpoint_voltage_lower_v=13.8)


def observation(**changes):
    values=dict(
        wall_upper_s=400.,possible_on_upper_s=400.,
        through_off_upper_s=15.,
        voltage_v=14.,current_a=.2,battery_temp_c=25.,
        reviewed_endpoint_hold_s=320.,native_fresh=True,
        session_stage_qualified=True,output_on_proven=True,
        physical_upper_bounds_qualified=True,
        physical_containment_qualified=True,
        current_setpoint_readback_qualified=True,
        free_cv_qualified=True)
    values.update(changes)
    return FinishObservation(**values)


class FinishProgramPolicyTests(unittest.TestCase):
    def test_pure_endpoint_requests_off_but_never_certifies_physical_completion(self):
        decision=decide_finish(program(),observation())
        self.assertIs(decision.disposition,FinishDisposition.REQUEST_OFF_ENDPOINT)
        self.assertTrue(decision.request_off)
        self.assertFalse(decision.can_claim_completed)
        self.assertFalse(decision.may_actuate)
        self.assertFalse(decision.metadata()["physical_off_proven"])
        self.assertFalse(decision.metadata()["can_claim_completed"])

    def test_no_default_numeric_values_and_strict_schema(self):
        for changed in (
            dict(current_setpoint_a=0.),
            dict(voltage_setpoint_v=True),
            dict(max_charge_wh=float("nan")),
            dict(max_charge_ah=float("inf")),
            dict(voltage_setpoint_v=15.),
            dict(current_setpoint_a=.8),
            dict(endpoint_current_upper_a=.9),
            dict(endpoint_hold_s=3000.),
            dict(max_possible_on_s=4000.),
            dict(source_reference=""),
            dict(endpoint_voltage_lower_v=14.1),
            dict(endpoint_voltage_lower_v=float("nan")),
        ):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                replace(program(),**changed)
        from runtime.charge.strategy.manufacturer_finish_program import FinishProgram
        with self.assertRaises(TypeError):
            FinishProgram()
        with self.assertRaises(ValueError):
            finish_program_from_document({**asdict(program()),"unknown":1})
        self.assertEqual(finish_program_from_document(asdict(program())),program())

    def test_unknown_physical_proof_and_replay_request_off_fail_closed(self):
        cases=(
            dict(wall_upper_s=None),dict(possible_on_upper_s=-1),
            dict(through_off_upper_s=None),dict(through_off_upper_s=0.),
            dict(voltage_v=float("nan")),dict(current_a=None),
            dict(battery_temp_c=float("inf")),
            dict(reviewed_endpoint_hold_s=None),
            dict(native_fresh=False),dict(session_stage_qualified=False),
            dict(output_on_proven=False),
            dict(physical_upper_bounds_qualified=False),
            dict(physical_containment_qualified=False),
            dict(current_setpoint_readback_qualified=False),
            dict(reviewed_endpoint_hold_s=410.),
            dict(possible_on_upper_s=600.),
        )
        for changed in cases:
            with self.subTest(changed=changed):
                outcome=decide_finish(program(),observation(**changed))
                self.assertEqual(outcome.disposition,FinishDisposition.REQUEST_OFF_DATA)
                self.assertTrue(outcome.request_off)
                self.assertFalse(outcome.may_actuate)

    def test_physical_envelope_outranks_positive_endpoint(self):
        for changed in (
            dict(voltage_v=15.),
            dict(current_a=.7),
            dict(battery_temp_c=35.),
        ):
            with self.subTest(changed=changed):
                outcome=decide_finish(program(),observation(**changed))
                self.assertIs(outcome.disposition,FinishDisposition.REQUEST_OFF_SAFETY)
                self.assertTrue(outcome.request_off)

    def test_conservative_through_off_budget_outranks_endpoint(self):
        for changed in (
            dict(wall_upper_s=3590.,possible_on_upper_s=600.),
            dict(possible_on_upper_s=2990.,wall_upper_s=2990.),
            dict(possible_on_upper_s=2990.,wall_upper_s=2990.,
                 through_off_upper_s=100.),
            dict(possible_on_upper_s=2999.,wall_upper_s=3599.),
        ):
            with self.subTest(changed=changed):
                result=decide_finish(program(),observation(**changed))
                self.assertIs(result.disposition,FinishDisposition.REQUEST_OFF_LIMIT)
        low_ah=replace(program(),max_charge_ah=.05)
        outcome=decide_finish(low_ah,observation())
        self.assertIs(outcome.disposition,FinishDisposition.REQUEST_OFF_LIMIT)
        low_wh=replace(program(),max_charge_wh=.5)
        outcome=decide_finish(low_wh,observation())
        self.assertIs(outcome.disposition,FinishDisposition.REQUEST_OFF_LIMIT)

    def test_continuation_does_not_infer_completion_from_current_only(self):
        for changed in (
            dict(current_a=.3),dict(reviewed_endpoint_hold_s=1.)):
            with self.subTest(changed=changed):
                d=decide_finish(program(),observation(**changed))
                self.assertIs(d.disposition,FinishDisposition.OBSERVE)
                self.assertFalse(d.request_off)
                self.assertFalse(d.can_claim_completed)

    def test_low_current_not_a_finish_when_cv_or_voltage_is_not_qualified(self):
        for changed in (dict(free_cv_qualified=False),
                        dict(voltage_v=13.0),
                        dict(voltage_v=13.79)):
            with self.subTest(changed=changed):
                d=decide_finish(program(),observation(**changed))
                self.assertIs(d.disposition,FinishDisposition.OBSERVE)
                self.assertFalse(d.request_off)
        # Old persisted methods are readable but never silently gain a
        # guessed manufacturer voltage threshold.
        original=asdict(program())
        original.pop("endpoint_voltage_lower_v")
        old=finish_program_from_document(original)
        self.assertIsNone(old.endpoint_voltage_lower_v)
        self.assertIs(decide_finish(old,observation()).disposition,
                      FinishDisposition.REQUEST_OFF_DATA)

    def test_complete_plan_cannot_be_attached_to_main_only(self):
        valid=replace(review(FinishRequirement.SEPARATE_FINISH_REQUIRED),
                      program=program())
        self.assertEqual(valid.program,program())
        self.assertEqual(manufacturer_finish_from_document(asdict(valid)),valid)
        with self.assertRaises(ValueError):
            replace(review(),program=program())
        with self.assertRaises(ValueError):
            replace(valid,evidence_reference="another_source")
        with self.assertRaises(ValueError):
            replace(valid,requirement=FinishRequirement.MAIN_ONLY)


class FinishProgramSqliteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.temp=tempfile.TemporaryDirectory()
        self.old=database.DB_PATH
        database.DB_PATH=str(Path(self.temp.name)/"bounded_finish.db")
        await init_battery_registry()
        fixture=ManufacturerFinishTests()
        self.battery=fixture.battery if hasattr(fixture,"battery") else None
        from pb_domain import BatteryIdentity,BatteryChemistry
        self.battery=BatteryIdentity("finish-battery",BatteryChemistry.CA_CA,72.,
                                     "Synthetic Maker","Model-77")
        await upsert_battery(self.battery,updated_at=100.)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.old
        self.temp.cleanup()

    async def test_real_append_only_roundtrip_with_exact_model_bounded_program(self):
        numeric=replace(review(FinishRequirement.SEPARATE_FINISH_REQUIRED),
                        program=program())
        original=ServiceReviewEvidence(
            function=FunctionalAssessment.UNKNOWN,history_kind="unknown",
            dangerous_defect=None,manufacturer_finish_review=numeric)
        id1=await record_service_review(
            "finish-battery",intent=ChargeIntent.NORMAL,recipe_scope="default",
            evidence=original,reviewed_at=110.)
        restored=await latest_service_review("finish-battery")
        self.assertTrue(restored.current)
        self.assertEqual(restored.review_id,id1)
        self.assertEqual(restored.evidence.manufacturer_finish_review,numeric)
        from application.main_manufacturer_finish_source import inspect_main_manufacturer_finish
        from types import SimpleNamespace
        host=SimpleNamespace(
            _v2_intent=ChargeIntent.NORMAL,
            _v2_battery_id="finish-battery",
            battery_type="Ca/Ca",
            _native_recipe_session_selection=None)
        result=await inspect_main_manufacturer_finish(
            host,electrical_profile_complete=True)
        self.assertEqual(result["status"],
                         "SEPARATE_FINISH_REQUIRES_INDEPENDENT_PROCEDURE")
        self.assertTrue(result["reviewed_numeric_program_present"])
        self.assertTrue(result["reviewed_numeric_endpoint_defined"])
        self.assertFalse(result["numeric_program_authorized"])
        self.assertFalse(result["manufacturer_finish_complete"])
        self.assertFalse(result["may_actuate"])
        self.assertFalse(result["physical_off_proven"])


if __name__=="__main__":
    unittest.main()
