"""D34.9b original single START -> actual FINISH -> D063 REST -> BW CAPACITY.

All hardware and independent metrology sources are virtual. No production I/O.
The original Step FINISH and D18 reducer/interlock actually execute; no
hand-built final result is injected into the composition.
"""
from __future__ import annotations

from dataclasses import asdict,replace
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
import aiosqlite
import database

from tests import test_d34_single_start_manufacturer_finish as finish_base
from tests import test_d34_single_start_paired_d18 as paired_base
from tests.test_d18_discharge_offline import program as discharge_program,sample
from runtime.discharge.program import DischargeProgram
from runtime.discharge.cdc_interlock import OutputState,Request
from runtime.discharge.offline_monitor import DischargeAttempt,observe_discharge
from runtime.discharge.capacity_start import bind_prepared_capacity_start
from application.guard_execution_owner_lock import GuardExecutionOwnerLock
from application.research_capacity_preparation import CapacityPreparationSources
from application.research_discharge_handoff import D18PairedTerminal
from application.research_session_readback import inspect_existing_research_session
from runtime.charge.observability.voltage_relaxation import VoltageRelaxationRecorder
from tests.test_voltage_relaxation import context,sample as rest_sample


def program_document(version):
    doc=finish_base.composed_finish(version)
    doc["id"]="nir_model_capacity"
    rest=doc["stages"][3]
    rest.update(working_s=60.,limits={"max_s":300.},
                method_reference="virtual:model:rest",
                method_profile={"kind":"rest","document":{
                    "method_reference":"virtual:model:rest",
                    "minimum_rest_s":60.,
                    "maximum_battery_temp_span_c":1.,
                    "maximum_reported_rest_current_a":.01,
                }})
    method=replace(discharge_program(),battery_id="efb-70",
                   method_reference="virtual:model:capacity")
    doc["stages"].insert(4,{
        "id":"load","operation":"capacity","method_reference":method.method_reference,
        "method_profile":{"kind":"d18","document":{
            **asdict(method),"mode":method.mode.value,"regulation":method.regulation.value}},
        "limits":{"max_s":75.,"max_sample_gap_s":12.},
    })
    return doc


class VirtualCapacityOwner(paired_base.VirtualOriginalD18PairedOwner):
    async def advance(self,*,session_id,stage_id,visit,program,
                      preparation_charge,preparation_rest,now_monotonic,
                      capacity_cursor,now_wall_s):
        assert preparation_charge==capacity_cursor.pending_capacity_charge
        assert preparation_rest==capacity_cursor.pending_capacity_rest
        assert program.mode is DischargeProgram.CAPACITY
        if self.pending:
            self.pending=False
        if self.bw is not OutputState.ON:
            async def prepare():
                attempt=DischargeAttempt(f"{session_id}:{stage_id}:{visit}",program,now_monotonic)
                self.attempt=bind_prepared_capacity_start(
                    capacity_cursor,attempt,started_at_s=now_wall_s,
                    last_state_change_at_s=preparation_charge.completed_at_s)
                return True
            request=await self.paired("DISCHARGE",before_bw_on=prepare)
            if request is not Request.BW_ON:
                return None
        elapsed=now_monotonic-self.attempt.start_monotonic_s
        volts=12.6 if elapsed==0 else 11.6 if elapsed<=5 else 10.8
        self.last_tick=observe_discharge(self.attempt,sample(now_monotonic,volts,3.))
        self.attempt=self.last_tick.attempt
        if not self.last_tick.decision.request_off:
            return self.last_tick
        request=await self.paired("STOP")
        assert request is Request.BW_OFF
        return D18PairedTerminal(
            session_id=session_id,stage_id=stage_id,visit=visit,
            tick=self.last_tick,final_facts=self.facts(),
            rd_off_reference="virtual:rd:r18-off",bw_off_reference="virtual:bw:off",
            physical_load_off_reference="virtual:load-disconnected",
            through_off_exposure_reference="virtual:through-off",
            review_reference="virtual:protocol-reviewed")


class OriginalCapacitySingleStart(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await finish_base.ResearchSingleStartManufacturerFinish.asyncSetUp(self)
        self.app.execution_port._guard_owner_lock=GuardExecutionOwnerLock()
        self.paired=VirtualCapacityOwner(self.app.execution_port)
        self.app._research_discharge_owner=self.paired
        self.model_reviews=[]
        self.isolation_reviews=[]
        self.app._research_capacity_sources=CapacityPreparationSources(
            None,self.review_model,self.review_isolation)
        self.pending.research_program_id="nir_model_capacity"
        self.research.save(program_document(1))
        self.research.save(program_document(2))

    async def asyncTearDown(self):
        await finish_base.ResearchSingleStartManufacturerFinish.asyncTearDown(self)

    def review_model(self,*args):
        self.model_reviews.append(args)
        return "virtual:independent-model-full-charge"

    def review_isolation(self,*args):
        self.isolation_reviews.append(args)
        return "virtual:independent-unloaded-rest"

    async def finish_tick(self,*args,**kwargs):
        return await finish_base.ResearchSingleStartManufacturerFinish.finish_tick(self,*args,**kwargs)

    async def prepare_original_capacity(self):
        host=await finish_base.ResearchSingleStartManufacturerFinish.complete_original_finish(self)
        return await self.record_original_rest(host,(435.,465.,495.),500.,3)

    async def record_original_rest(self,host,stamps,advance_at,rest_index):
        cursor=host._research_sequence_cursor
        charge=cursor.pending_capacity_charge
        self.assertIsNotNone(charge)
        self.assertTrue(charge.valid_for("efb-70"))
        self.assertEqual(len(self.model_reviews),1)
        self.assertEqual(self.paired.actions,[])
        # REAL D063 recorder, same database the original read-only producer uses.
        path=Path(database.DB_PATH).with_name("voltage_relaxation.db")
        async with aiosqlite.connect(path) as db:
            recorder=VoltageRelaxationRecorder()
            for stamp in stamps:
                await self.finish_tick(stamp,output=False)
                kwargs=context(live=rest_sample(v=13.1,temp=22.),stage="Done",
                    now=self.wall_base+stamp,epoch=charge.completed_at_s,
                    session=charge.charge_session_reference,next_stage="DONE")
                kwargs["safe_wait_stage"]="Done"
                kwargs["battery_id"]="efb-70"
                await recorder.observe(db,**kwargs)
            self.assertEqual(host._research_sequence_cursor.position,rest_index)
            self.assertEqual(self.paired.actions,[])
        advanced=await self.finish_tick(advance_at,output=False)
        self.assertIn("rest -> load",advanced.get("log_event",""))
        cursor=host._research_sequence_cursor
        self.assertTrue(cursor.pending_capacity_rest.valid_for(charge))
        self.assertEqual(len(self.isolation_reviews),1)
        self.assertEqual(self.paired.actions,[])
        return host

    async def test_one_original_start_actual_finish_recorded_rest_and_capacity(self):
        host=await self.prepare_original_capacity()
        cursor=host._research_sequence_cursor
        for stamp in (505.,510.,515.,520.,525.,530.):
            actions=await self.finish_tick(stamp,output=False)
            self.assertNotIn("RESEARCH_STOP",actions.get("log_event",""))
            if host._research_sequence_cursor.position==len(cursor.plan.steps):
                break
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)
        self.assertEqual(host._research_sequence_cursor.position,len(cursor.plan.steps))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual([x["stage"] for x in history],
                         ["diagnose","native_main","reviewed_finish","rest","load","disposition"])
        result=history[-2]["observed"]["discharge"]
        self.assertEqual(result["finalized_result"],"FULL_PROTOCOL_RESULT")
        self.assertGreater(result["observed_ah"],0.)
        readback=inspect_existing_research_session(
            path=self.session_file,kind="composite",session_id=host._research_session_id,
            program=self.research.load("nir_model_capacity",1))
        self.assertEqual(readback["status"],"RECIPE_SEQUENCE_FINISHED")
        self.assertEqual(readback["events"][-2]["observed"]["discharge"]["finalized_result"],
                         "FULL_PROTOCOL_RESULT")
        enables=[a for a in self.app.execution_port.physical if a[0]=="enable"]
        self.assertEqual(len(enables),2)
        self.assertEqual(enables[-1],("enable",host._research_model_finish_plan.recipe.steps[0]["params"]["voltage_v"]))

    async def test_missing_independent_sources_denies_before_any_ON(self):
        from application.start_transaction_service import start_profile_transactional_result
        from tests.test_start_transaction_service import FakeMessage
        self.app._research_capacity_sources=None
        result=await start_profile_transactional_result(self.app,FakeMessage(),self.pending)
        self.assertFalse(result.started)
        self.assertIn("independent model/isolation",result.reason)
        self.assertEqual(self.paired.actions,[])
        self.assertEqual(self.app.execution_port.physical,[])

    async def test_active_capacity_fault_stops_BW_through_same_owner(self):
        host=await self.prepare_original_capacity()
        await self.finish_tick(505.,output=False)
        await self.finish_tick(510.,output=False)
        self.assertIs(self.paired.bw,OutputState.ON)
        # Exceed the declared stage limit while the virtual load remains ON.
        result=await self.finish_tick(590.,output=False)
        self.assertIn("RESEARCH_STOP",result["log_event"])
        self.assertIs(self.paired.bw,OutputState.OFF)
        self.assertTrue(host._research_sequence_cursor.halted)
        self.assertEqual(self.paired.actions.count("BW_ON"),1)
        self.assertEqual(self.paired.actions.count("BW_OFF"),1)

    async def begin_main_only_capacity(self,*,recharge=False,guarded=False,
                                       comparative=False,program_transform=None):
        from battery_registry import record_service_review,latest_service_review
        from pb_domain import ChargeIntent
        from runtime.charge.evidence.manufacturer_finish_review import FinishRequirement
        from application.main_endpoint_projection import project_main_endpoint
        from runtime.charge.decisions import AuthorityAction,AuthorityDecision
        from runtime.charge.evidence.first_stage import FirstStageAssessment,FirstStageState
        from application.main_post_off_rest_receipt import persist_normal_terminal_off_observation
        from runtime.charge.runtime.normal_completion import complete_normal_charge
        from application.start_transaction_service import start_profile_transactional_result
        from tests.test_start_transaction_service import FakeMessage
        # Real existing review store and original typed endpoint producer.
        # The virtual MAIN endpoint inputs are explicit synthetic fixtures,
        # not evidence that the whole electrochemical charge waveform was run.
        await record_service_review(
            "efb-70",intent=ChargeIntent.NORMAL,recipe_scope="native:nir_native:1",
            reviewed_at=975.,evidence=replace((await latest_service_review(
                "efb-70",intent=ChargeIntent.NORMAL,
                recipe_scope="default")).evidence,
                manufacturer_finish_review=replace(self.reviewed,
                    requirement=FinishRequirement.MAIN_ONLY,program=None)))
        doc=program_document(3)
        doc["stages"].pop(2)
        if recharge or comparative:
            from copy import deepcopy
            original=doc["stages"]
            final_charge=deepcopy(original[1])
            final_charge["id"]="final_recharge"
            if comparative:
                middle=deepcopy(original[1])
                middle["id"]="post_measurement_main"
                second_rest=deepcopy(original[2])
                second_rest["id"]="post_rest"
                second_load=deepcopy(original[3])
                second_load["id"]="post_load"
                original[-1:-1]=[middle,second_rest,second_load,final_charge]
            else:
                original.insert(-1,final_charge)
            doc["limits"]["max_total_s"]=14400.
            doc["limits"]["max_transitions"]=25
        if program_transform is not None:
            # One positive physical virtual E2E may insert independently
            # reviewed original D18 methods between two comparable CAPACITY
            # visits without a second synthetic START/charge fixture.
            doc=program_transform(doc)
        self.research.save(doc)
        self.pending.research_program_version=3
        self.app._research_capacity_sources=CapacityPreparationSources(
            self.review_model,None,self.review_isolation,
            getattr(self,"comparison_review",None) if comparative else None)
        admitted=await start_profile_transactional_result(self.app,FakeMessage(),self.pending)
        self.assertTrue(admitted.started,admitted)
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        await self.finish_tick(100.,output=False)
        await self.finish_tick(101.,output=False)
        from unittest.mock import patch
        if guarded:
            from runtime.charge.strategy.main_current_guard import MainCurrentGuard
            from charge_controller import ManagedChargeController
            from types import MethodType
            # The generic START fixture overrides _main_target. Exercise the
            # actual production target implementation for this guarded case.
            host._main_target=MethodType(ManagedChargeController._main_target,host)
            guard=MainCurrentGuard.start(
                session_id=host._v2_trace_session_id,battery_id=host._v2_battery_id,
                segment_id=host._v2_trace_session_id+":MAIN",capacity_ah=70.,
                recipe_initial_current_a=7.,now_s=102.)
            # Virtual acknowledged prior ratchet, not real hardware evidence.
            host._main_current_guard=replace(guard,hardware_limit_a=3.,
                last_output_on=True,last_stage_main=True,proposal_sequence=1)
            host._device_set_voltage=14.8
            host._device_set_current=3.
            with patch("runtime.charge.session_document_projection.time.time",return_value=self.wall_base+102.):
                host._save_session(14.8,.5,.01)
        with patch("runtime.charge.session_document_projection.time.time",
                   return_value=self.wall_base+120.):
            complete_normal_charge(host,actions={},now=self.wall_base+120.,
                voltage=14.7,current=.2,temp=25.,ah=.08,reason="virtual_main_endpoint")
        project_main_endpoint(host,native={"eligible":True,"reason":"free_native_cv"},
            first_stage=FirstStageAssessment(FirstStageState.TAIL_READY,.003,.3,.004,True,"virtual"),
            decision=AuthorityDecision(AuthorityAction.COMPLETE_NORMAL,"virtual"),
            is_cv=True,is_cc=False,timestamp_s=self.wall_base+120.)
        await self.app.execution_port.request_verified_off()
        self.assertTrue(persist_normal_terminal_off_observation(
            host,witness="execution-port-off:virtual-main-only",
            observed_at_s=self.wall_base+122.,session_file=self.session_file))
        advanced=await self.finish_tick(123.,output=False)
        self.assertIn("native_main -> rest",advanced.get("log_event",""))
        host=await self.record_original_rest(host,(125.,155.,185.),190.,2)
        self.assertEqual(len(self.model_reviews),1)
        self.assertEqual(host._research_sequence_cursor.pending_capacity_charge.physical_off_reference,
                         "execution-port-off:virtual-main-only")
        self.assertEqual(self.paired.actions,[])
        return host

    async def test_main_only_original_model_projection_and_native_off_prepare_capacity(self):
        await self.begin_main_only_capacity()
