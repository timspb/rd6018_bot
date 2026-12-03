"""Original D34 programme readout from a real virtual D18 canonical session.

No Telegram output or this test's synthetic readback is a hardware grant.
"""
from __future__ import annotations

from copy import deepcopy
from html import escape
from unittest import IsolatedAsyncioTestCase,TestCase

from application.research_program_read_model import (
    ResearchProgramStatus,original_research_status,
)
from runtime.ui.telegram.research_program import format_research_program_status
from tests import test_d34_one_start_original_capacity as base
from tests.test_d34_repeated_manufacturer_finish import RepeatedManufacturerFinish


class ModelProjection(TestCase):
    def make_view(self,**kwargs):
        data=dict(
            session_id="run:A",battery_id="EFB <model>",
            program_id="test <svg>",version=2,status="RECIPE_SEQUENCE_FINISHED",
            current_stage=None,current_operation=None,
            total_completed=7,total_plan_stages=9,
            original_visits=(("diagnostics",1),),
            last_events=(("native","COMPLETED"),("load","COMPLETED")),
            capacity_pair=None,completed_physical_treatments=(),
            observed_charge_ah=12.,observed_discharge_ah=8.)
        data.update(kwargs)
        return ResearchProgramStatus(**data)

    def test_completed_view_escapes_all_identifiers_no_hardware_claim(self):
        rendered=format_research_program_status(self.make_view())
        self.assertIn("test &lt;svg&gt;",rendered)
        self.assertIn("EFB &lt;model&gt;",rendered)
        self.assertNotIn("<svg>",rendered)
        self.assertIn("Не подтверждает Output OFF",rendered)
        self.assertNotIn("START разрешён",rendered)

    def test_report_comparable_significance_is_not_causality(self):
        result=dict(status="COMPARABLE_REVIEWED",first_observed_ah=39.8,
                    second_observed_ah=43.2,
                    automatically_proves_recovery=False,
                    observed_change_assessment=dict(
                        status="OBSERVED_GAIN_EXCEEDS_REVIEWED_BAND",
                        causal_recovery_proven=False))
        rendered=format_research_program_status(
            self.make_view(capacity_pair=result))
        self.assertIn("39.80 → 43.20",rendered)
        self.assertIn("прирост",rendered)
        self.assertIn("причинность не доказаны",rendered)
        self.assertNotIn("эффективность DESULF доказана",rendered)

    def test_no_independent_comparability_never_displays_recovery_gain(self):
        result=dict(status="COMPARABILITY_NOT_ESTABLISHED",
                    first_observed_ah=28.,second_observed_ah=44.)
        rendered=format_research_program_status(
            self.make_view(capacity_pair=result))
        self.assertNotIn("28.00 → 44.00",rendered)
        self.assertIn("Сопоставимость не установлена",rendered)

    def test_unknown_status_preserves_original_content_as_escaped(self):
        rendered=format_research_program_status(
            self.make_view(status="<danger>"))
        self.assertIn("&lt;danger&gt;",rendered)
        self.assertNotIn("<danger>",rendered)

    def test_intervention_counts_do_not_claim_chemical_mechanism(self):
        rendered=format_research_program_status(self.make_view(
            completed_physical_treatments=(
                ("STEP","s1","execution-port-off:1"),
                ("STEP","s2","execution-port-off:2"),
                ("DESULF","s3","execution-port-off:3"),
            )))
        self.assertIn("STEP ×2",rendered)
        self.assertIn("DESULF ×1",rendered)
        self.assertNotIn("PbSO4 удалён",rendered)


class RealCanonicalSession(IsolatedAsyncioTestCase):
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

    async def test_one_start_history_is_visible_as_readonly(self):
        host=await base.OriginalCapacitySingleStart.prepare_original_capacity(self)
        from runtime.charge.persistence import read_canonical_session
        doc=read_canonical_session(self.session_file)
        current=original_research_status(
            doc,session_id=host._v2_trace_session_id,battery_id="efb-70")
        self.assertIsNotNone(current)
        self.assertEqual(current.program_id,"nir_model_capacity")
        self.assertEqual(current.current_stage,"load")
        self.assertEqual(current.current_operation,"capacity")
        self.assertEqual(current.total_completed,4)
        self.assertFalse(current.physically_verified_now)
        self.assertFalse(current.actuators_enabled_by_report)
        self.assertTrue(any(x[0]=="finish" for x in
                            current.completed_physical_treatments)==False)
        self.assertIsNone(original_research_status(
            doc,session_id=host._v2_trace_session_id,battery_id="another-AKB"))
        self.assertIsNone(original_research_status(
            doc,session_id="another-session"))
        modified=deepcopy(doc)
        modified["research_composite_session_v1"]["stage_results"][0]["stage"]="tampered"
        with self.assertRaises(ValueError):
            original_research_status(
                modified,session_id=host._v2_trace_session_id,battery_id="efb-70")


if __name__=="__main__":
    import unittest
    unittest.main()
