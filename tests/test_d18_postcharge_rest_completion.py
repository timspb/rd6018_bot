"""Positive D063 -> D18 REST acceptance on actual recorder SQLite, synthetic proof."""
from __future__ import annotations

from dataclasses import replace
import unittest

import aiosqlite

from application.postcharge_rest_completion import qualify_recorded_postcharge_rest
from runtime.discharge.charge_preparation import ReviewedFullChargePreparation
from runtime.charge.observability.voltage_relaxation import VoltageRelaxationRecorder
from tests.test_voltage_relaxation import context,sample


class ModelRestCompletionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db=await aiosqlite.connect(":memory:")
        self.addAsyncCleanup(self.db.close)
        self.recorder=VoltageRelaxationRecorder()
        self.charge=ReviewedFullChargePreparation(
            battery_id="test-battery",
            model_profile_reference="manufacturer:model:edition",
            charge_session_reference="s1",
            physical_off_reference="execution-port-off:virtual",
            independent_review_reference="independent:charge:accepted",
            completed_at_s=1000.,
            model_profile_applicability_reviewed=True,
            model_charge_endpoint_reviewed=True,
            physical_off_independently_reviewed=True,
        )
        self.calls=[]
        self.params=dict(
            charge=self.charge,db=self.db,
            model_rest_method_reference="manufacturer:rest:edition",
            minimum_rest_s=3600.,
            maximum_battery_temp_span_c=1.,
            maximum_reported_rest_current_a=.01,
            isolation_review=self.isolation,
        )

    def isolation(self,battery,session,started,last):
        self.calls.append((battery,session,started,last))
        return "external:off-and-no-load:qualified"

    async def record(self, *, battery="test-battery", session="s1",
                     sample_times=range(0,3601,60), temp=22.):
        for elapsed in sample_times:
            kwargs=context(
                live=sample(v=13.3-.001*(elapsed/60),temp=temp),
                stage="Done",now=1000+elapsed,epoch=1000,
                session=session,next_stage="DONE")
            kwargs["safe_wait_stage"]="Done"
            kwargs["battery_id"]=battery
            await self.recorder.observe(self.db,**kwargs)

    async def test_real_d063_native_off_segment_qualifies_positive_existing_d18_rest(self):
        await self.record()
        rest=await qualify_recorded_postcharge_rest(**self.params)
        self.assertIsNotNone(rest)
        self.assertTrue(rest.valid_for(self.charge))
        self.assertTrue(rest.comparable_starting_conditions_reviewed)
        self.assertTrue(rest.physical_output_off_throughout_reviewed)
        self.assertTrue(rest.rest_observation_reference.startswith("d063:"))
        self.assertEqual(self.calls,[("test-battery","s1",1000.,4600.)])

    async def test_existing_d18_capacity_sequence_accepts_real_recorded_rest(self):
        from runtime.discharge.service_composition import (
            ServiceModules, compose_service_plan,
        )
        from runtime.discharge.sequence import (
            SequenceCursor, SequenceStepKind, complete_reviewed_step,
            inspect_sequence,
        )
        from tests.test_d18_discharge_offline import program
        await self.record()
        rest=await qualify_recorded_postcharge_rest(**self.params)
        self.assertIsNotNone(rest)
        plan=compose_service_plan(ServiceModules(
            battery_id="test-battery",review_reference="independent:service",
            diagnosis_reference="independent:diagnosis",
            baseline_capacity=replace(program(),battery_id="test-battery"),
            final_charge_reference="independent:final-charge",
        ))
        cursor=SequenceCursor(plan)
        def advance(**kwargs):
            nonlocal cursor
            current=inspect_sequence(cursor)
            outcome=complete_reviewed_step(
                cursor,step_reference=current.next_reference,
                independent_rd_off=True,independent_bw_off=True,
                physical_load_off=True,exposure_bounded_until_off=True,
                independent_review_accepted=True,**kwargs)
            cursor=outcome.cursor
            return outcome
        diagnosed=advance(
            diagnostics_accepted=True,
            diagnostic_decision_reference="independent:diagnosis")
        self.assertIs(diagnosed.cursor.plan.steps[1].kind,
                      SequenceStepKind.CHARGE_REVIEW)
        charged=advance(
            charge_method_completed=True,
            full_charge_preparation=self.charge)
        self.assertIs(charged.cursor.plan.steps[2].kind,
                      SequenceStepKind.REST_REVIEW)
        rested=advance(
            rest_comparable=True,
            postcharge_rest_review=rest)
        self.assertIs(rested.cursor.plan.steps[3].kind,
                      SequenceStepKind.DISCHARGE)
        self.assertEqual(rested.cursor.pending_capacity_rest,rest)
        self.assertEqual(rested.cursor.pending_capacity_charge,self.charge)
        self.assertFalse(rested.may_actuate)

    async def test_earlier_same_session_safe_wait_does_not_mask_postcharge_rest(self):
        for stamp in (600,660,720):
            kwargs=context(live=sample(v=13.1,temp=22.),stage="Done",
                           now=stamp,epoch=600,session="s1",next_stage="DONE")
            kwargs["safe_wait_stage"]="Done"
            kwargs["battery_id"]="test-battery"
            await self.recorder.observe(self.db,**kwargs)
        await self.record()
        rest=await qualify_recorded_postcharge_rest(**self.params)
        self.assertIsNotNone(rest)
        self.assertEqual(rest.started_at_s,1000.)
        self.assertEqual(self.calls,[("test-battery","s1",1000.,4600.)])

    async def test_without_independent_isolation_no_positive_rest(self):
        await self.record()
        self.params["isolation_review"]=lambda *args: None
        self.assertIsNone(await qualify_recorded_postcharge_rest(**self.params))

    async def test_short_rest_gap_and_wrong_session_never_call_physical_reviewer(self):
        await self.record(sample_times=range(0,901,60))
        self.assertIsNone(await qualify_recorded_postcharge_rest(**self.params))
        self.assertEqual(self.calls,[])
        self.params["charge"]=replace(self.charge,charge_session_reference="different")
        self.assertIsNone(await qualify_recorded_postcharge_rest(**self.params))
        self.assertEqual(self.calls,[])

    async def test_unknown_temperature_and_current_leakage_do_not_qualify(self):
        await self.record()
        await self.db.execute(
            "UPDATE voltage_relaxation_samples SET battery_temp_c=NULL "
            "WHERE timestamp_s=2020")
        await self.db.commit()
        self.assertIsNone(await qualify_recorded_postcharge_rest(**self.params))
        self.assertEqual(self.calls,[])
        await self.db.execute(
            "UPDATE voltage_relaxation_samples SET battery_temp_c=22 "
            "WHERE timestamp_s=2020")
        await self.db.execute(
            "UPDATE voltage_relaxation_samples SET battery_current_a=.025 "
            "WHERE timestamp_s=2020")
        await self.db.commit()
        self.assertIsNone(await qualify_recorded_postcharge_rest(**self.params))
        self.assertEqual(self.calls,[])

    async def test_worker_gap_does_not_invent_full_rest(self):
        await self.record(sample_times=(0,60,120,180,600,660,720,3600))
        self.assertIsNone(await qualify_recorded_postcharge_rest(**self.params))
        self.assertEqual(self.calls,[])


if __name__=="__main__":
    unittest.main()

