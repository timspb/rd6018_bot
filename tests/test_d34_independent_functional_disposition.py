from __future__ import annotations

import time
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase,TestCase
from pathlib import Path

import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,
    latest_service_review,
)
from pb_domain import BatteryIdentity,BatteryChemistry,ChargeIntent
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment,ServiceReviewEvidence,
)
from runtime.charge.evidence.functional_comparison import (
    FunctionalMetric,FunctionalMeasurement,ReviewedFunctionalComparison,
)
from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from application.research_service_functional_outcome import (
    independent_d11_function,
)
from application.start_transaction_service import start_profile_transactional_result
from application.research_session_readback import inspect_existing_research_session
from runtime.charge.persistence import read_canonical_session
from tests.test_start_transaction_service import FakeMessage
from tests.test_d34_research_program_browser import simple_doc
from tests import test_d34_single_start_virtual_owner as base


def reviewed_functional_pair(treatment):
    when=1000.
    before=FunctionalMeasurement(
        "efb-70",FunctionalMetric.MATCHED_START_LOAD_VOLTAGE_V,
        11.8,.05,when+100.,"independent:load-before",
        "independent:load-protocol-v3","reviewed:charge-rest-prep",25.,True)
    after=FunctionalMeasurement(
        "efb-70",FunctionalMetric.MATCHED_START_LOAD_VOLTAGE_V,
        12.5,.05,when+300.,"independent:load-after",
        "independent:load-protocol-v3","reviewed:charge-rest-prep",25.2,True)
    return ReviewedFunctionalComparison(
        before,after,when+200.,treatment,
        "reviewed:load-pair",.1,12.,1.)


class OriginalD11IndependentFunction(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await base.OriginalStartCompositionAcceptance.asyncSetUp(self)
        await database.close_db()
        self.previous_database=database.DB_PATH
        database.DB_PATH=str(Path(self.root.name)/"service-review.sqlite")
        await init_battery_registry()
        await upsert_battery(BatteryIdentity(
            "efb-70",BatteryChemistry.EFB,70.,"Virtual Maker","EFB"),
            updated_at=900.)
        self.research.save(simple_doc("nir_function_decision","efb-70"))
        self.pending.research_program_id="nir_function_decision"
        self.pending.research_program_version=1
        self.pending.intent=ChargeIntent.NORMAL

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.previous_database
        await base.OriginalStartCompositionAcceptance.asyncTearDown(self)

    async def tick(self,*args,**kwargs):
        return await base.OriginalStartCompositionAcceptance.tick(
            self,*args,**kwargs)

    async def test_real_original_one_start_function_sufficient_no_recovery_no_actuator(self):
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        diagnosed=await self.tick(100.,output=False)
        self.assertIn("review",diagnosed.get("log_event",""))
        await record_service_review(
            "efb-70",intent=ChargeIntent.NORMAL,recipe_scope="default",
            reviewed_at=1101.,evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.ADEQUATE,
                function_reference="independent:tested-use-case",
                history_kind="unknown",
                dangerous_defect=False,
                defect_reference="independent:inspection-record",
                ordinary_charge_needed=False,
                charge_need_reference="independent:charge-need-clear"))
        step=await self.tick(102.,output=False)
        self.assertIn("disposition",step.get("log_event",""))
        completed=await self.tick(103.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",completed.get("log_event",""))
        self.assertEqual(self.app.execution_port.physical,[])
        history=host._research_sequence_cursor.research_stage_history
        decision=history[-1]["observed"]["service_disposition"]
        self.assertEqual(decision["recommended_next_action"],
                         "USE_FOR_REVIEWED_FUNCTION")
        self.assertEqual(decision["independent_functional_suitability"],
                         "ADEQUATE")
        self.assertTrue(decision["operational_function_supported"])
        self.assertFalse(decision["treatment_causality_proven"])
        self.assertFalse(decision["chemical_restoration_proven"])
        self.assertFalse(decision["may_start_next_charge"])
        self.assertEqual(host._v2_trace_session_id,sid)
        from runtime.ui.telegram.research_program import (
            format_research_program_status,
        )
        from application.research_program_read_model import (
            original_research_status,
        )
        raw=read_canonical_session(self.session_file)
        ui=original_research_status(raw,session_id=sid,battery_id="efb-70")
        display=format_research_program_status(ui)
        self.assertIn("ПОДТВЕРЖДЕНА",display)
        self.assertNotIn("Пригодность: НЕ УСТАНОВЛЕНА",display)


class OriginalIndependentPairedFunction(TestCase):
    def test_exact_original_treatment_reference_required_for_after_recovery_fitness(self):
        from tests.test_d34_final_service_disposition import D11DecisionPolicy
        program,cursor=D11DecisionPolicy().make_original_cursor()
        program["stages"].insert(1,{
            "id":"reviewed_desulf","operation":"desulf",
            "method_reference":"independent:method"})
        event={"stage":"reviewed_desulf","visit":1,"outcome":"COMPLETED",
               "verified_off_reference":"execution-port-off:actual",
               "observed":{"model_desulf":{
                   "budget_retirement_reference":"original:retired-budget",
               }}}
        # This is the pure functional-comparison read model. The real D18
        # integration proof is exercised independently above; do not forge
        # a SequenceCursor with an inconsistent immutable original plan.
        cursor=SimpleNamespace(research_stage_history=(
            cursor.research_stage_history[0],event,
            cursor.research_stage_history[1]))
        original=SimpleNamespace(
            current=True,reviewed_at=1400.,
            identity=SimpleNamespace(battery_id="other:battery"),
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.ADEQUATE,
                function_reference="independent:after",
                history_kind="unknown",dangerous_defect=False,
                defect_reference="independent:physical-inspection",
                ordinary_charge_needed=False,
                charge_need_reference="independent:charge-need",
                functional_comparison=reviewed_functional_pair(
                    "original:retired-budget")))
        self.assertEqual(independent_d11_function(
            program,cursor,original)["status"],"UNKNOWN")
        original.identity.battery_id="efb-70"
        program["battery_id"]="efb-70"
        positive=independent_d11_function(program,cursor,original)
        self.assertEqual(positive["status"],"ADEQUATE")
        self.assertTrue(positive["matched_post_treatment_function"])
        self.assertFalse(positive["chemical_restoration_proven"])
        original.evidence=ServiceReviewEvidence(
            function=FunctionalAssessment.ADEQUATE,
            function_reference="independent:after",
            history_kind="unknown",
            dangerous_defect=False,
            defect_reference="independent:physical-inspection",
            ordinary_charge_needed=False,
            charge_need_reference="independent:charge-need",
            functional_comparison=reviewed_functional_pair(
                "other:unrelated-treatment"))
        missed=independent_d11_function(program,cursor,original)
        self.assertEqual(missed["status"],"UNKNOWN")


from tests import test_d34_method_local_normal_desulf_normal as original_path


class RealPostTreatmentFunctionalD11(
        original_path.IndependentNormalDesulfNormal):
    """Positive D11 using the SAME actual original D18 budget/port history."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self._independent_review_written=False

    async def tick(self,t,*,output=False,current=0.,mode=0):
        host=self.app.charge_controller
        cursor=getattr(host,"_research_sequence_cursor",None)
        if (not self._independent_review_written and cursor is not None
                and cursor.position<len(cursor.plan.steps)
                and cursor.plan.steps[cursor.position].reference=="disposition"):
            budget=host._research_desulf_completed
            self.assertEqual(budget["review_id"],self.review_id)
            pair=ReviewedFunctionalComparison(
                FunctionalMeasurement(
                    "efb-70",FunctionalMetric.MATCHED_START_LOAD_VOLTAGE_V,
                    11.8,.05,self.wall_base+115.,
                    "independent:before-load",
                    "independent:reviewed-load-method",
                    "reviewed:full-charge-rest",25.,True),
                FunctionalMeasurement(
                    "efb-70",FunctionalMetric.MATCHED_START_LOAD_VOLTAGE_V,
                    12.5,.05,self.wall_base+138.,
                    "independent:after-load",
                    "independent:reviewed-load-method",
                    "reviewed:full-charge-rest",25.2,True),
                self.wall_base+119.,
                budget["budget_retirement_reference"],
                "reviewed:matched-load-function",
                .1,12.,1.,
            )
            await record_service_review(
                "efb-70",intent=ChargeIntent.NORMAL,recipe_scope="default",
                reviewed_at=self.wall_base+143.,
                evidence=ServiceReviewEvidence(
                    function=FunctionalAssessment.ADEQUATE,
                    function_reference="independent:post-recovery-use-case",
                    history_kind="unknown",dangerous_defect=False,
                    defect_reference="independent:physical-inspection",
                    ordinary_charge_needed=False,
                    charge_need_reference="independent:post-model-recharge",
                    functional_comparison=pair))
            self._independent_review_written=True
        return await super().tick(t,output=output,current=current,mode=mode)

    async def test_independent_current_review_follows_actual_desulf_and_second_main(self):
        await super().test_one_start_complete_original_normal_desulf_normal()
        self.assertTrue(self._independent_review_written)
        host=self.app.charge_controller
        result=host._research_sequence_cursor.research_stage_history[-1][
            "observed"]["service_disposition"]
        self.assertEqual(result["independent_functional_suitability"],"ADEQUATE")
        self.assertTrue(result["post_treatment_functional_pair_verified"])
        self.assertTrue(result["operational_function_supported"])
        self.assertEqual(result["recommended_next_action"],
                         "USE_FOR_REVIEWED_FUNCTION")
        self.assertFalse(result["battery_return_to_service_proven"])
        self.assertFalse(result["chemical_restoration_proven"])
        self.assertFalse(result["may_start_next_charge"])


if __name__=="__main__":
    import unittest
    unittest.main()
