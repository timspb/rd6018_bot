from __future__ import annotations

"""D34.22 — actual original ONE START PARTIAL D18 load -> model MAIN+FINISH."""

from dataclasses import asdict,replace
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from runtime.discharge.program import DischargeProgram
from runtime.charge.persistence import read_canonical_session
from tests.test_d18_discharge_offline import program as discharge_program
from tests import test_d34_single_start_manufacturer_finish as finish_base
from tests import test_d34_single_start_paired_d18 as partial_base
from application.guard_execution_owner_lock import GuardExecutionOwnerLock
from application.start_transaction_service import start_profile_transactional_result
from application.main_finish_continuation import (
    request_main_finish_off,commit_verified_main_off_to_finish,
)
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation,
)
from tests.test_start_transaction_service import FakeMessage


def partial_then_model_program(version=1):
    doc=finish_base.composed_finish(version)
    doc["id"]="nir_partial_then_full_model"
    doc["limits"]["max_total_s"]=14000.
    reviewed=replace(discharge_program(DischargeProgram.PARTIAL),
                     battery_id="efb-70",
                     method_reference="original:reviewed-partial-dose")
    doc["stages"].insert(1,{
        "id":"load","operation":"bw_discharge",
        "method_reference":reviewed.method_reference,
        "method_profile":{
            "kind":"d18","document":{
                **asdict(reviewed),"mode":reviewed.mode.value,
                "regulation":reviewed.regulation.value,
            },
        },
        "limits":{"max_s":75.,"max_sample_gap_s":12.},
    })
    return doc


class OneStartPartialToManufacturerFinish(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await finish_base.ResearchSingleStartManufacturerFinish.asyncSetUp(self)
        self.app.execution_port._guard_owner_lock=GuardExecutionOwnerLock()
        self.paired=partial_base.VirtualOriginalD18PairedOwner(
            self.app.execution_port)
        self.app._research_discharge_owner=self.paired
        self.research.save(partial_then_model_program())
        self.pending.research_program_id="nir_partial_then_full_model"
        self.pending.research_program_version=1

    async def asyncTearDown(self):
        await finish_base.ResearchSingleStartManufacturerFinish.asyncTearDown(self)

    async def finish_tick(self,*args,**kwargs):
        return await finish_base.ResearchSingleStartManufacturerFinish.finish_tick(
            self,*args,**kwargs)

    async def test_real_partial_load_then_manufacturer_recharge_in_one_original_start(self):
        admitted=await start_profile_transactional_result(
            self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        sid=host._v2_trace_session_id
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        initial=await self.finish_tick(100.,output=False)
        self.assertIn("load",initial.get("log_event",""))
        for t in (101.,106.,111.,116.,121.,126.,131.,136.,141.,146.,151.,156.,161.):
            outcome=await self.finish_tick(t,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if getattr(host._research_native_stage_binding,"stage_id",None)==(
                    "native_main"):
                break
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        hist=host._research_sequence_cursor.research_stage_history
        self.assertEqual(hist[-1]["stage"],"load")
        self.assertEqual(hist[-1]["observed"]["discharge"]["finalized_result"],
                         "PARTIAL")
        self.assertGreater(hist[-1]["observed"]["discharge"]["observed_ah"],0.)
        self.assertEqual(host._research_native_stage_binding.stage_id,
                         "native_main")
        self.assertEqual(host._v2_trace_session_id,sid)
        self.assertEqual(self.paired.path.value,"CLOSED")

        now=t+10.
        actions={}
        self.assertTrue(request_main_finish_off(
            host,actions=actions,now=self.wall_base+now,
            voltage=14.,current=.2,ah=.15))
        first_off=await self.app.execution_port.disable(
            SimpleNamespace(requested_voltage_v=0.))
        commit_verified_main_off_to_finish(
            host,port=self.app.execution_port,
            main_off_witness=first_off.native_off_witness_reference,
            observed_at_s=self.wall_base+now+1)
        accepted=await self.finish_tick(now+5,output=False)
        self.assertNotIn("RESEARCH_STOP",accepted.get("log_event",""))
        for sec in (15.,75.,135.,195.,255.,315.):
            current=await self.finish_tick(now+sec,output=True,current=.2)
            self.assertNotIn("RESEARCH_STOP",current.get("log_event",""))
        actual=persist_normal_terminal_off_observation
        def exact(controller,*,witness,observed_at_s):
            return actual(controller,witness=witness,
                          observed_at_s=observed_at_s,
                          session_file=self.session_file)
        with patch(
          "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
          side_effect=exact):
            terminal=await self.finish_tick(now+317.,output=False)
        self.assertNotIn("RESEARCH_STOP",terminal.get("log_event",""))
        self.assertFalse(host._model_finish_watchdog_armed)
        for k in (now+320.,now+325.,now+330.,now+350.,now+355.):
            outcome=await self.finish_tick(k,output=False)
            self.assertNotIn("RESEARCH_STOP",outcome.get("log_event",""))
            if outcome.get("log_event")=="RESEARCH_PROGRAM_FINISHED":
                break
        self.assertEqual(outcome.get("log_event"),"RESEARCH_PROGRAM_FINISHED")
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],[
            "diagnose","load","native_main","reviewed_finish",
            "rest","disposition"])
        outcome=history[-1]["observed"]["service_disposition"]
        self.assertEqual(outcome["original_completed_capacity_visits"],0)
        self.assertEqual(outcome["postcapacity_return_state"],
                         "MODEL_CHARGE_AFTER_DISCHARGE_OBSERVED")
        self.assertFalse(outcome["requires_model_recharge_before_return"])
        self.assertFalse(outcome["battery_return_to_service_proven"])
        self.assertFalse(outcome["chemical_restoration_proven"])
        self.assertEqual([x[0] for x in self.edge],["arm","clear"])
        raw=read_canonical_session(self.session_file)
        self.assertEqual(raw["v2_trace_session_id"],sid)


if __name__=="__main__":
    import unittest
    unittest.main()
