"""D34.13b real D18 disposition and D11 evidence-bounded next action.

Real original virtual programme owners run; synthetic physics cannot prove
real recovery. Results stay in the one original canonical session history.
"""
from __future__ import annotations

from dataclasses import replace
from unittest import IsolatedAsyncioTestCase,TestCase
from copy import deepcopy

from application.research_program_read_model import original_research_status
from application.research_service_disposition import disposition_from_original_history
from runtime.ui.telegram.research_program import format_research_program_status
from tests import test_d34_one_start_original_capacity as base


class OriginalD18Finish(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await base.OriginalCapacitySingleStart.asyncSetUp(self)

    async def asyncTearDown(self):
        await base.OriginalCapacitySingleStart.asyncTearDown(self)

    def review_model(self,*args):
        return base.OriginalCapacitySingleStart.review_model(self,*args)

    def review_isolation(self,*args):
        return base.OriginalCapacitySingleStart.review_isolation(self,*args)

    async def finish_tick(self,*args,**kwargs):
        return await base.OriginalCapacitySingleStart.finish_tick(self,*args,**kwargs)

    async def record_original_rest(self,*args,**kwargs):
        return await base.OriginalCapacitySingleStart.record_original_rest(self,*args,**kwargs)

    async def test_real_original_model_finish_capacity_then_d11_disposition(self):
        host=await base.OriginalCapacitySingleStart.prepare_original_capacity(self)
        for stamp in (505.,510.,515.,520.,525.,530.):
            outcome=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if host._research_sequence_cursor.position==len(
                    host._research_sequence_cursor.plan.steps):
                break
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual(history[-1]["stage"],"disposition")
        outcome=history[-1]["observed"]["service_disposition"]
        self.assertEqual(outcome["schema"],1)
        self.assertEqual(outcome["program_id"],"nir_model_capacity")
        self.assertEqual(outcome["original_completed_capacity_visits"],1)
        self.assertEqual(outcome["recommended_next_action"],"REVIEW")
        self.assertEqual(outcome["independent_capacity_comparability"],
                         "NOT_ASSESSED")
        self.assertEqual(outcome["independent_functional_suitability"],"UNKNOWN")
        self.assertEqual(outcome["postcapacity_return_state"],"RECHARGE_REQUIRED")
        self.assertTrue(outcome["requires_model_recharge_before_return"])
        self.assertFalse(outcome["battery_return_to_service_proven"])
        self.assertFalse(outcome["current_physical_output_off_claimed"])
        self.assertFalse(outcome["may_start_next_charge"])
        self.assertFalse(outcome["chemical_restoration_proven"])
        from runtime.charge.persistence import read_canonical_session
        raw=read_canonical_session(self.session_file)
        actual=original_research_status(raw,
            session_id=host._v2_trace_session_id,battery_id="efb-70")
        self.assertEqual(actual.service_disposition,outcome)
        rendered=format_research_program_status(actual)
        self.assertIn("Итог обслуживания",rendered)
        self.assertIn("Повторный START",rendered)
        self.assertIn("Пригодность: НЕ УСТАНОВЛЕНА",rendered)
        self.assertIn("повторный модельный заряд НЕ ПОДТВЕРЖДЁН",rendered)
        self.assertIn("Не возвращать АКБ в эксплуатацию",rendered)
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)


class RepeatedFullCapacityDisposition(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from tests.test_d34_repeated_manufacturer_finish import RepeatedManufacturerFinish
        self.original=RepeatedManufacturerFinish
        await self.original.asyncSetUp(self)

    async def asyncTearDown(self):
        await self.original.asyncTearDown(self)

    def review_model(self,*args):
        return self.original.review_model(self,*args)

    def review_isolation(self,*args):
        return self.original.review_isolation(self,*args)

    async def finish_tick(self,*args,**kwargs):
        return await self.original.finish_tick(self,*args,**kwargs)

    async def record_original_rest(self,*args,**kwargs):
        return await self.original.record_original_rest(self,*args,**kwargs)

    async def prepare_original_capacity(self):
        return await self.original.prepare_original_capacity(self)

    async def second_charge(self):
        return await self.original.second_charge(self)

    async def test_true_original_three_full_finishes_two_capacity_service_result(self):
        await self.original.test_second_finishes_and_d063_rest_before_second_capacity(self)
        host=self.app.charge_controller
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual(len(history),12)
        self.assertEqual(history[-1]["stage"],"disposition")
        outcome=history[-1]["observed"]["service_disposition"]
        self.assertEqual(outcome["original_completed_capacity_visits"],2)
        self.assertEqual(outcome["postcapacity_return_state"],
                         "MODEL_CHARGE_AFTER_CAPACITY_OBSERVED")
        self.assertFalse(outcome["requires_model_recharge_before_return"])
        self.assertFalse(outcome["battery_return_to_service_proven"])
        self.assertEqual(outcome["independent_capacity_comparability"],
                         "COMPARABILITY_NOT_ESTABLISHED")
        self.assertEqual(outcome["recommended_next_action"],"REVIEW")
        self.assertTrue(outcome["programme_method_finished"])
        self.assertFalse(outcome["may_start_next_charge"])
        self.assertFalse(outcome["may_start_next_discharge"])
        self.assertFalse(outcome["treatment_causality_proven"])
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        self.assertEqual([x[0] for x in self.edge],
                         ["arm","clear","arm","clear","arm","clear"])


class D11DecisionPolicy(TestCase):
    def make_original_cursor(self,assessment=None,status="COMPARABLE_REVIEWED",
                             original_step=False):
        from runtime.discharge.sequence import (
            SequenceStep,SequencePlan,SequenceCursor,SequenceStepKind)
        from runtime.charge.programs.research_program_schema import (
            validate_research_program)
        from runtime.charge.programs.research_program_library import ResearchProgramLibrary
        import json
        stages=[
            {"id":"diagnose","operation":"diagnostics",
             "limits":{"max_s":10.},"transitions":[{"to":"assess"}],
             "max_visits":1},
            {"id":"assess","operation":"analysis",
             "limits":{"max_s":10.},
             "transitions":[{"to":"disposition"}],
             "max_visits":1},
            {"id":"disposition","operation":"disposition",
             "limits":{"max_s":10.},"transitions":[],"max_visits":1},
        ]
        program=dict(id="synthetic_outcome",version=1,battery_id="safe:A",
             purpose="research",limits=dict(max_total_s=500.,max_transitions=3),
             stages=stages)
        program=validate_research_program(program)
        plan=SequencePlan(
            battery_id="safe:A",review_reference="original:D18:test",
            steps=(
                SequenceStep(SequenceStepKind.INITIAL_DIAGNOSTICS,"diagnose"),
                SequenceStep(SequenceStepKind.ANALYSIS_REVIEW,"assess"),
                SequenceStep(SequenceStepKind.SERVICE_DISPOSITION,"disposition")),
            max_discharge_attempts=1,
            research_document_json=json.dumps(program,sort_keys=True))
        events=(
            {"stage":"diagnose","visit":1,"outcome":"COMPLETED",
             "next_stage":"assess","observed":{}},
            {"stage":"assess","visit":1,"outcome":"COMPLETED",
             "next_stage":"disposition","observed":{
                 "capacity_comparison":{
                     "status":status,
                     "observed_change_assessment":{
                         "status":assessment or
                                  "UNCERTAINTY_OR_CRITERIA_NOT_REVIEWED"}
                 }}},
        )
        cursor=SequenceCursor(
            plan,position=2,completed=("diagnose","assess"),
            diagnostic_decision_reference="original:test:diagnosis",
            research_stage_history=events)
        return program,cursor

    def test_scientific_gain_never_proves_function_or_causality(self):
        program,cursor=self.make_original_cursor(
            "OBSERVED_GAIN_EXCEEDS_REVIEWED_BAND")
        result=disposition_from_original_history(
            program=program,cursor=cursor,off_proven=True)
        self.assertEqual(result["recommended_next_action"],
                         "ASSESS_OPERATIONAL_FUNCTION")
        self.assertEqual(result["independent_functional_suitability"],"UNKNOWN")
        self.assertFalse(result["chemical_restoration_proven"])
        self.assertFalse(result["may_start_next_charge"])

    def test_adequate_function_prevents_unproductive_recovery_loop(self):
        program,cursor=self.make_original_cursor(
            "OBSERVED_CHANGE_WITHIN_REVIEWED_EQUIVALENCE_BAND")
        # A reviewed capacity effect can be small while battery function
        # is independently sufficient. The need for an ordinary charge and
        # dangerous-defect check remains unresolved, so do not claim USE.
        # Extend the immutable original D18 plan and its history together:
        # an ad-hoc event cannot be appended to an already pinned cursor.
        from runtime.discharge.sequence import SequenceStep,SequenceStepKind
        from runtime.charge.programs.research_program_schema import (
            validate_research_program)
        import json
        program["stages"][0]["transitions"]=[{"to":"special"}]
        program["stages"].insert(1,{
            "id":"special","operation":"desulf",
            "method_reference":"independent:reviewed-step",
            "limits":{"max_s":10.},"max_visits":1,
            "transitions":[{"to":"assess"}]})
        program["limits"]["max_transitions"]=4
        program=validate_research_program(program)
        plan=replace(
            cursor.plan,
            steps=(cursor.plan.steps[0],
                   SequenceStep(SequenceStepKind.TREATMENT_EXECUTION,"special"),
                   *cursor.plan.steps[1:]),
            research_document_json=json.dumps(program,sort_keys=True))
        event={"stage":"special","visit":1,"outcome":"COMPLETED",
               "verified_off_reference":"execution-port-off:step",
               "observed":{"model_desulf":{"budget_retirement_reference":"budget:step"}}}
        cursor=replace(
            cursor,plan=plan,position=3,
            completed=("diagnose","special","assess"),
            research_stage_history=(
                cursor.research_stage_history[0],event,
                cursor.research_stage_history[1]))
        outcome=disposition_from_original_history(
            program=program,cursor=cursor,off_proven=True,
            independent_function={
                "status":"ADEQUATE",
                "function_reference":"independent:matched-post-service",
                "independent_no_charge_need":False,
                "independent_defect_absence":False,
            })
        self.assertEqual(outcome["recommended_next_action"],
                         "ASSESS_OPERATIONAL_FUNCTION")
        self.assertFalse(outcome["operational_function_supported"])
        self.assertFalse(outcome["battery_return_to_service_proven"])
        self.assertFalse(outcome["may_start_next_charge"])

    def test_independently_reviewed_decline_stops_method(self):
        program,cursor=self.make_original_cursor(
            "OBSERVED_LOSS_EXCEEDS_REVIEWED_BAND")
        result=disposition_from_original_history(
            program=program,cursor=cursor,off_proven=True)
        self.assertEqual(result["recommended_next_action"],
                         "STOP_METHOD_AND_REVIEW")

    def test_no_conclusion_when_capacity_not_comparable(self):
        program,cursor=self.make_original_cursor(
            "OBSERVED_GAIN_EXCEEDS_REVIEWED_BAND",
            status="COMPARABILITY_NOT_ESTABLISHED")
        result=disposition_from_original_history(
            program=program,cursor=cursor,off_proven=True)
        self.assertEqual(result["recommended_next_action"],"REVIEW")
        self.assertEqual(result["independent_capacity_change"],"UNKNOWN")

    def test_off_not_confirmed_cannot_finalize_disposition(self):
        program,cursor=self.make_original_cursor()
        with self.assertRaisesRegex(ValueError,"fresh R18 OFF"):
            disposition_from_original_history(
                program=program,cursor=cursor,off_proven=False)
        with self.assertRaisesRegex(ValueError,"fresh R18 OFF"):
            disposition_from_original_history(
                program=program,cursor=replace(cursor,halted=True),
                off_proven=True)


if __name__=="__main__":
    import unittest
    unittest.main()
