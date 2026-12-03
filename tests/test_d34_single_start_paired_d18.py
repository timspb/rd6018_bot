"""ONE canonical START -> actual virtual Step CV/REST/D18 PARTIAL/repeat/result.

The test DOES NOT hand a predeclared completion to D18. The existing
advance_paired_existing_owner performs synthetic RD/BW/XH physical transitions
under ONE ExecutionPort lock, while the actual original observe_discharge
reduces fresh qualified fake Kelvin samples every tick. No real A1-A7 proof.
"""
from __future__ import annotations

from dataclasses import asdict,replace
import json

from runtime.discharge.program import DischargeProgram
from runtime.discharge.offline_monitor import DischargeAttempt,observe_discharge
from runtime.discharge.cdc_interlock import (
    InterlockFacts,OutputState,ChargePath,Request,
)
from runtime.discharge.stop_policy import Reason
from application.bw600_guarded_operation import advance_paired_existing_owner
from application.research_discharge_handoff import D18PairedTerminal
from application.guard_execution_owner_lock import GuardExecutionOwnerLock
from application.start_transaction_service import start_profile_transactional_result
from application.research_session_readback import inspect_existing_research_session
from tests.test_d18_discharge_offline import program as d18_program,sample as d18_sample
from tests.test_start_transaction_service import FakeMessage
from tests.test_d34_single_start_virtual_owner import (
    OriginalStartCompositionAcceptance,research_doc,
)


def d18_composite(version):
    doc=research_doc(version)
    method=replace(d18_program(DischargeProgram.PARTIAL),
                   battery_id="efb-70",method_reference="D18:fake:paired")
    payload={**asdict(method),"mode":method.mode.value,
             "regulation":method.regulation.value}
    doc["stages"].insert(3,{
        "id":"load","operation":"bw_discharge",
        "method_reference":method.method_reference,
        "method_profile":{"kind":"d18","document":payload},
        "limits":{"max_s":75,"discharge_ah":1.,"max_sample_gap_s":12.},
        "max_visits":2})
    return doc


class VirtualOriginalD18PairedOwner:
    """Test-only synthetic stage hardware behind the ORIGINAL shared port."""
    physical_acceptance_proven=True  # *synthetic* A1-A7; never node104
    def __init__(self,port):
        self.port=port
        self.bw=OutputState.OFF
        self.path=ChargePath.CLOSED
        self.pending=False
        self.actions=[]
        self.visit_key=None
        self.attempt=None
        self.last_tick=None

    def facts(self):
        return InterlockFacts(
            rd=(OutputState.ON if self.port.hass.live["switch"]=="on"
                else OutputState.OFF),
            bw=self.bw,path=self.path,fresh=True,
            safety_ok=True,admitted=True,
            independent_switch_control=True,
            nonconducting=self.path is ChargePath.OPEN and not self.pending,
            charge_path_ready=self.path is ChargePath.CLOSED and not self.pending)

    async def paired(self,goal,*,before_bw_on=None):
        async def dispatch(request):
            self.actions.append(request.value)
            if request is Request.OPEN_PATH:
                self.path=ChargePath.OPEN
                self.pending=True
            elif request is Request.CLOSE_PATH:
                self.path=ChargePath.CLOSED
                self.pending=True
            elif request is Request.BW_ON:
                self.bw=OutputState.ON
            elif request is Request.BW_OFF:
                self.bw=OutputState.OFF
            elif request is Request.RD_OFF:
                self.port.hass.live["switch"]="off"
            elif request is Request.STOP_ALL:
                self.bw=OutputState.OFF
                self.port.hass.live["switch"]="off"
        return await advance_paired_existing_owner(
            port=self.port,goal=goal,read_facts=self._read_facts,
            dispatch=dispatch,pending_switch=lambda:self.pending,
            before_bw_on=before_bw_on)

    async def _read_facts(self):
        return self.facts()

    async def stop(self):
        await self.paired("STOP")
        return self.facts()

    async def prepare_charge_path(self):
        if self.pending:
            self.pending=False
        await self.paired("CHARGE_PREPARE")
        return self.facts()

    async def read_charge_path(self):
        return self.facts()

    async def advance(self,*,session_id,stage_id,visit,program,
                      preparation_charge,preparation_rest,now_monotonic):
        assert preparation_charge is None and preparation_rest is None
        key=(session_id,stage_id,visit)
        if key!=self.visit_key:
            self.visit_key=key
            self.attempt=None
            self.last_tick=None
        if self.pending:
            # Fresh independent fake XH contact evidence after the prior
            # switching command, not the command receipt itself.
            self.pending=False
        if self.bw is not OutputState.ON:
            command=await self.paired("DISCHARGE")
            if command is not Request.BW_ON:
                return None
            self.attempt=DischargeAttempt(
                f"{session_id}:{stage_id}:{visit}",program,now_monotonic)
        elapsed=now_monotonic-self.attempt.start_monotonic_s
        volts=12.6 if elapsed==0 else 12.1 if elapsed<=5 else 11.8
        self.last_tick=observe_discharge(
            self.attempt,d18_sample(now_monotonic,volts,3.))
        self.attempt=self.last_tick.attempt
        if not self.last_tick.decision.request_off:
            return self.last_tick
        self.bw=OutputState.ON
        request=await self.paired("STOP")
        assert request is Request.BW_OFF
        terminal=self.facts()
        assert terminal.rd is OutputState.OFF
        assert terminal.bw is OutputState.OFF
        assert terminal.path is ChargePath.OPEN
        return D18PairedTerminal(
            session_id=session_id,stage_id=stage_id,visit=visit,
            tick=self.last_tick,final_facts=terminal,
            rd_off_reference="native:virtual:rd-r18-off",
            bw_off_reference="virtual:independent:bw-off",
            physical_load_off_reference="virtual:load-disconnected",
            through_off_exposure_reference="virtual:bounded-through-off",
            review_reference="virtual:stage-reviewed-after-load-off")


class SingleStartPairedD18(OriginalStartCompositionAcceptance):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.app.execution_port._guard_owner_lock=GuardExecutionOwnerLock()
        self.paired=VirtualOriginalD18PairedOwner(self.app.execution_port)
        self.app._research_discharge_owner=self.paired
        self.research.save(d18_composite(3))
        self.research.save(d18_composite(4))

    async def paired_version(self,version):
        self.pending.research_program_version=version
        message=FakeMessage()
        answer=await start_profile_transactional_result(
            self.app,message,self.pending)
        self.assertTrue(answer.started,(answer,message.answers))
        self.assertEqual(self.app.execution_port.physical,[])
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        stage_count=[]
        now=100.
        for _ in range(95):
            now+=5
            seq=host._research_sequence_cursor
            if seq.position==len(seq.plan.steps):
                break
            stage=seq.plan.steps[seq.position].reference
            stage_count.append(stage)
            if stage=="charge":
                # Real fake RD current decays only after virtual port ON.
                if self.app.hass.live["switch"]=="on":
                    age=now-host._research_stage_started_monotonic
                    amp=max(.3,1.3-age*.02)
                    active=True
                else:
                    amp=0.
                    active=False
            else:
                amp=0.
                active=False
            actions=await self.tick(now,output=active,current=amp)
            self.assertFalse(seq.halted,(stage,actions))
            if "RESEARCH_STOP" in actions.get("log_event",""):
                self.fail(f"original paired research owner halted: {actions}")
        self.assertEqual(host._research_sequence_cursor.position,
                         len(host._research_sequence_cursor.plan.steps))
        history=host._research_sequence_cursor.research_stage_history
        self.assertEqual(
            [x["stage"] for x in history].count("load"),2)
        self.assertEqual(
            [x["outcome"] for x in history if x["stage"]=="charge"],
            ["GOAL_REACHED","GOAL_REACHED"])
        self.assertEqual(len(set(
            x["discharge_session"] for x in history
            if x["stage"]=="load")),2)
        self.assertEqual(self.paired.actions.count("BW_ON"),2)
        self.assertEqual(self.paired.actions.count("BW_OFF"),2)
        # D34.12: the original paired owner must positively CLOSE XH before
        # the second physical Step after a prior D18 load, and OPEN again
        # before BW_ON. The older assumption of one opening was unsafe.
        self.assertEqual(self.paired.actions.count("OPEN_PATH"),2)
        self.assertEqual(self.paired.actions.count("CLOSE_PATH"),1)
        self.assertEqual(self.app.execution_port.physical.count(
            ("enable",14.4)),2)
        readback=inspect_existing_research_session(
            path=self.session_file,kind="composite",
            session_id=host._research_session_id,
            program=self.research.load("nir_single_start",version))
        self.assertEqual(readback["status"],"RECIPE_SEQUENCE_FINISHED")
        self.assertEqual(readback["stage_visits"]["load"],2)
        self.assertGreater(
            readback["observed_program_dose"]["observed_charge_ah"],0.)
        self.assertGreater(
            readback["observed_program_dose"]["observed_discharge_ah"],0.)
        self.assertEqual(
            readback["observed_program_dose"]["d18_qualified_visits"],2)
        self.assertFalse(readback["physical_output_off_confirmed_now"])

    async def test_A1_A7_missing_denies_D18_START_without_RD_or_BW_commands(self):
        self.app._research_discharge_owner=None
        self.pending.research_program_version=3
        message=FakeMessage()
        answer=await start_profile_transactional_result(
            self.app,message,self.pending)
        self.assertFalse(answer.started)
        self.assertIn("paired D18/BW owner is not accepted",answer.reason)
        self.assertEqual(self.app.execution_port.physical,[])
        self.assertEqual(self.paired.actions,[])
        self.assertFalse(self.session_file.exists())

    async def test_v3_one_original_START_real_virtual_D18_two_visits(self):
        await self.paired_version(3)

    async def test_v4_immutable_revision_one_original_START_real_virtual_D18(self):
        await self.paired_version(4)
