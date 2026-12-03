"""D34.21: a physically completed PARTIAL D18 load still removes charge.

Only original executed D18 virtual owner/actual canonical session data is used.
No treatment, new charge or physical acceptance inferred.
"""
from __future__ import annotations

from copy import deepcopy
from unittest import TestCase

from application.research_postload_obligation import original_postload_obligation
from tests.test_d34_postcapacity_return import original_history
from tests.test_d34_single_start_paired_d18 import SingleStartPairedD18


class OriginalPartialD18EndToEnd(SingleStartPairedD18):
    async def test_actual_one_start_2_partial_D18_visits_report_discharge(self):
        await self.paired_version(3)
        host=self.app.charge_controller
        history=host._research_sequence_cursor.research_stage_history
        program=self.research.load("nir_single_start",3)
        loads=[e for e in history if e["stage"]=="load"]
        self.assertEqual(len(loads),2)
        self.assertEqual([x["observed"]["discharge"]["finalized_result"]
                          for x in loads],["PARTIAL","PARTIAL"])
        self.assertTrue(all(x["observed"]["discharge"]["off_proven"]
                            for x in loads))
        self.assertTrue(all(x["observed"]["discharge"]["observed_ah"]>0
                            for x in loads))
        outcome=original_postload_obligation(program,history)
        self.assertEqual(outcome.status,"RECHARGE_REQUIRED")
        self.assertEqual(outcome.last_discharge_stage,"load")
        self.assertEqual(outcome.last_discharge_mode,"PARTIAL")
        self.assertGreater(outcome.observed_ah,0.)
        self.assertGreater(outcome.observed_wh,0.)
        self.assertIsNone(outcome.subsequent_model_charge_stage)
        self.assertTrue(outcome.terminal_off_proven)
        self.assertIsNone(outcome.last_full_capacity_stage)
        disposition=history[-1]["observed"]["service_disposition"]
        self.assertTrue(disposition["requires_model_recharge_before_return"])
        self.assertFalse(disposition["operational_function_supported"])
        self.assertEqual(disposition["postload_discharge_state"],outcome.to_document())
        self.assertFalse(disposition["may_start_next_charge"])
        self.assertFalse(disposition["battery_return_to_service_proven"])
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        from runtime.charge.persistence import read_canonical_session
        from application.research_program_read_model import original_research_status
        from runtime.ui.telegram.research_program import format_research_program_status
        raw=read_canonical_session(self.session_file)
        result=original_research_status(
            raw,session_id=host._v2_trace_session_id,battery_id="efb-70")
        message=format_research_program_status(result)
        self.assertIn("После фактического разряда",message)
        self.assertIn("Не возвращать АКБ в эксплуатацию",message)


class IndependentPostloadEvidence(TestCase):
    def test_halted_original_D18_load_read_model_never_advises_auto_charge(self):
        from dataclasses import replace
        from runtime.charge.persistence import read_canonical_session
        from runtime.ui.telegram.research_program import format_research_program_status
        from application.research_program_read_model import (
            ResearchProgramStatus,
        )
        view=ResearchProgramStatus(
            session_id="original:session",battery_id="efb-70",
            program_id="virtual",version=1,status="STOP_AND_REVIEW",
            current_stage="load",current_operation="bw_discharge",
            total_completed=0,total_plan_stages=3,
            original_visits=(),last_events=(),capacity_pair=None,
            completed_physical_treatments=(),
            observed_charge_ah=0.,observed_discharge_ah=0.,
            interrupted_load_warning="D18_LOAD_INTERRUPTED_OFF_AND_SOC_UNVERIFIED")
        message=format_research_program_status(view)
        self.assertIn("Разряд остановлен или прерван",message)
        self.assertIn("запрещено автоматически начинать заряд",message)

    def test_existing_full_C20_followed_manufacturer_finish_is_still_valid(self):
        document,events,after,finish=original_history()
        original=original_postload_obligation(document,events+[after,finish])
        self.assertEqual(original.status,
                         "MODEL_CHARGE_AFTER_CAPACITY_OBSERVED")
        self.assertEqual(original.subsequent_model_charge_stage,"after")

    def test_reviewed_short_load_requires_charge_need_decision_not_auto_on(self):
        document,events,after,finish=original_history()
        method={"id":"load_test","operation":"bw_discharge",
                "method_profile":{"kind":"d18","document":{"mode":"LOAD_TEST"}}}
        document["stages"].insert(-1,method)
        event={
            "stage":"load_test","outcome":"COMPLETED","observed":{
                "discharge":{
                    "finalized_result":"PARTIAL","off_proven":True,
                    "observed_ah":.01,"observed_wh":.13,
                    "rd_off_reference":"physical:rd",
                    "bw_off_reference":"physical:bw",
                    "physical_load_off_reference":"physical:load",
                    "through_off_exposure_reference":"physical:through",
                }
            },
        }
        original=original_postload_obligation(document,events+[after,finish,event])
        self.assertEqual(original.status,"CHARGE_STATE_REVIEW_REQUIRED")
        self.assertEqual(original.last_discharge_stage,"load_test")
        self.assertIsNone(original.subsequent_model_charge_stage)
        self.assertGreater(original.observed_wh,0.)


if __name__=="__main__":
    import unittest
    unittest.main()
