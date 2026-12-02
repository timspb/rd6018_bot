"""Exact manufacturer MAIN_ONLY completion through original D18 preparation."""
from __future__ import annotations

from dataclasses import replace
import unittest

from application.main_only_charge_completion import qualify_main_only_full_charge
from runtime.charge.evidence.main_endpoint_assessment import (
    MainEndpointAssessment,MainEndpointStatus,
)
from tests.test_d08_model_charge_preparation_status import ChargePreparationTests


class PositiveMainOnlyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fixture=ChargePreparationTests(methodName="test_real_model_review_main_only_does_not_make_capacity_ready")
        fixture.setUp()
        self.battery,self.session,self.review=fixture.battery,fixture.session,fixture.review
        self.endpoint=MainEndpointAssessment(
            MainEndpointStatus.PROFILE_COMPLETE,"synthetic_completed",
            "CV",True,True)
        self.calls=[]
        self.params=dict(
            battery=self.battery,terminal_session=self.session,
            current_review=self.review,endpoint=self.endpoint,
            endpoint_trace_session_id="s1",endpoint_observed_at_s=1599.,
            independent_model_review=self.accept,
        )

    def accept(self,battery,method,sid,endpoint_at,off_at):
        self.calls.append((battery,method,sid,endpoint_at,off_at))
        return "independent:model-full-charge:measurement-7"

    async def test_true_model_main_only_acceptance_yields_existing_d18_charge(self):
        result=await qualify_main_only_full_charge(**self.params)
        self.assertIsNotNone(result)
        self.assertTrue(result.valid_for(self.battery.battery_id))
        self.assertEqual(result.charge_session_reference,"s1")
        self.assertEqual(result.completed_at_s,1601.)
        self.assertEqual(result.model_profile_reference,self.review.evidence.manufacturer_finish_review.evidence_reference)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.calls[0][2:],("s1",1599.,1601.))

    async def test_main_only_then_d063_rest_then_d18_capacity_preparation(self):
        import aiosqlite
        from application.postcharge_rest_completion import qualify_recorded_postcharge_rest
        from runtime.charge.observability.voltage_relaxation import VoltageRelaxationRecorder
        from tests.test_voltage_relaxation import context,sample
        from runtime.discharge.sequence import (
            SequenceCursor,complete_reviewed_step,inspect_sequence,SequenceStepKind,
        )
        from runtime.discharge.service_composition import ServiceModules,compose_service_plan
        from tests.test_d18_discharge_offline import program
        charge=await qualify_main_only_full_charge(**self.params)
        self.assertIsNotNone(charge)
        async with aiosqlite.connect(":memory:") as db:
            recorder=VoltageRelaxationRecorder()
            for seconds in range(0,3601,60):
                item=context(
                    live=sample(v=13.1-.001*seconds/60,temp=22.),
                    stage="Done",now=1601.+seconds,epoch=1601.,
                    session="s1",next_stage="DONE",profile="Ca/Ca")
                item["safe_wait_stage"]="Done"
                item["battery_id"]=self.battery.battery_id
                await recorder.observe(db,**item)
            rest=await qualify_recorded_postcharge_rest(
                db,charge=charge,
                model_rest_method_reference="manual:synthetic:rest:edition-7",
                minimum_rest_s=3600.,maximum_battery_temp_span_c=1.,
                maximum_reported_rest_current_a=.01,
                isolation_review=lambda *args: "independent:unloaded:verified",
            )
        self.assertIsNotNone(rest)
        plan=compose_service_plan(ServiceModules(
            battery_id=self.battery.battery_id,
            review_reference="independent:service",
            diagnosis_reference="independent:initial:diagnosis",
            baseline_capacity=replace(program(),battery_id=self.battery.battery_id),
            final_charge_reference="independent:operational:charge",
        ))
        cursor=SequenceCursor(plan)
        def advance(**kwargs):
            nonlocal cursor
            item=inspect_sequence(cursor)
            result=complete_reviewed_step(
                cursor,step_reference=item.next_reference,
                independent_rd_off=True,independent_bw_off=True,
                physical_load_off=True,exposure_bounded_until_off=True,
                independent_review_accepted=True,**kwargs)
            cursor=result.cursor
            return result
        advance(diagnostics_accepted=True,
                diagnostic_decision_reference="independent:initial:diagnosis")
        advance(charge_method_completed=True,full_charge_preparation=charge)
        result=advance(rest_comparable=True,postcharge_rest_review=rest)
        self.assertIs(result.cursor.plan.steps[result.cursor.position].kind,
                      SequenceStepKind.DISCHARGE)
        self.assertEqual(result.cursor.pending_capacity_charge,charge)
        self.assertEqual(result.cursor.pending_capacity_rest,rest)
        self.assertFalse(result.may_actuate)

    async def test_separate_finish_not_claimed_from_main_even_after_off(self):
        from runtime.charge.evidence.manufacturer_finish_review import FinishRequirement
        altered=replace(self.review,evidence=replace(
            self.review.evidence,manufacturer_finish_review=replace(
                self.review.evidence.manufacturer_finish_review,
                requirement=FinishRequirement.SEPARATE_FINISH_REQUIRED)))
        self.params["current_review"]=altered
        self.assertIsNone(await qualify_main_only_full_charge(**self.params))
        self.assertEqual(self.calls,[])

    async def test_missing_independent_proof_does_not_claim_full_charge(self):
        self.params["independent_model_review"]=lambda *args: None
        self.assertIsNone(await qualify_main_only_full_charge(**self.params))

    async def test_ordinary_charge_without_review_is_not_qualified(self):
        self.params["current_review"]=None
        self.assertIsNone(await qualify_main_only_full_charge(**self.params))
        self.assertEqual(self.calls,[])

    async def test_unqualified_or_foreign_cv_never_calls_model_reviewer(self):
        for changed in (
            dict(endpoint=replace(self.endpoint,free_cv_confirmed=False)),
            dict(endpoint=replace(self.endpoint,electrical_profile_complete=False)),
            dict(endpoint=replace(self.endpoint,status=MainEndpointStatus.CV_IN_PROGRESS)),
            dict(endpoint_trace_session_id="other"),
            dict(endpoint_observed_at_s=1602.),
            dict(terminal_session={**self.session,"v2_battery_id":"other"}),
            dict(terminal_session={**self.session,"normal_terminal_off_observed_v1":None}),
        ):
            with self.subTest(changed=changed):
                self.calls.clear()
                self.assertIsNone(await qualify_main_only_full_charge(
                    **(self.params|changed)))
                self.assertEqual(self.calls,[])

    async def test_same_source_as_off_or_method_cannot_be_an_independent_review(self):
        for reference in (
            self.session["normal_terminal_off_observed_v1"]["off_witness"],
            self.review.evidence.manufacturer_finish_review.evidence_reference,
            "s1",
        ):
            with self.subTest(reference=reference):
                self.params["independent_model_review"]=lambda *args: reference
                self.assertIsNone(await qualify_main_only_full_charge(**self.params))


if __name__=="__main__":
    unittest.main()
