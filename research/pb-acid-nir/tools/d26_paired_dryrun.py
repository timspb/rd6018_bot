"""D26 paired software test using *existing* RD ExecutionPort and VirtualESP.
No physical transports, firmware binary emulation, production owner or app wiring.
Run with the path to the RD checkout. All numeric limits in fixtures are synthetic.
"""
import asyncio
import os
import sys
import unittest
from dataclasses import replace
from pathlib import Path as FsPath
from types import SimpleNamespace
from unittest.mock import patch
from d19_bw600_codec import Mode
from d19_bw600_emulator import State, ReviewedLoad
from d20_bw600_wire_test import usb_apply,wifi_apply
from d19_bw600_emulator import settings_match
from d22_cdc_contract import Path, Facts, Action, next_action
from d26_bw600_adapter import Transport, Adapter, PathObservation, applicable_path
from d13_discharge_policy_offline import Facts as DischargeFacts, Limits, Exposure, decide, finalize, Result, Reason

if __name__=="__main__":
    if len(sys.argv)!=2: raise SystemExit("usage: d26_paired_dryrun.py RD_CHECKOUT")
    repo=FsPath(sys.argv.pop()).resolve()
    if not (repo/"tools/rd6018_full_stack_dryrun.py").is_file(): raise SystemExit("missing RD checkout")
    sys.path.insert(0,str(repo))

from tools.rd6018_full_stack_dryrun import VirtualESP,build_port
from runtime.optional_modules import ModuleManager,ModuleSpec

PROFILE=ReviewedLoad(Mode.CC,3.6,10.5,13.2,5,80,86400,40,70)

class Bench:
    """Test composition only; D22 is the sole decision function in this fixture.
    Fake path observation deliberately independent of mode/run acknowledgement."""
    def __init__(self,transport=Transport.USB):
        self.esp=VirtualESP()
        assert self.esp.arm_managed()
        self.port=build_port(self.esp,quarantine=False)
        self.lock=self.port._guard_owner_lock # existing lock, no new lock
        self.adapter=Adapter(transport)
        self.bw=State.OFF
        self.path=Path.OPEN
        self.epoch=1
        self.revision=0
        self.observation=None
        self.pending_path=None
        self.qualified_settings=False
        self.connected=True
        self.fault=False
        self.trace=[]
        self.independent_control=True
        self.fail_bw_off=False
        self.observe_path()

    def observe_path(self,qualified=True):
        self.observation=PathObservation(self.path,self.epoch,self.revision,qualified,
                                         self.path is Path.OPEN,self.path is Path.CLOSED)
        if qualified and self.pending_path is self.path: self.pending_path=None
    async def facts(self,admitted=True):
        live=await self.port.read_live()
        # Fixture only: VirtualESP provides real repository's virtual R18 and
        # callback metadata. NOT a substitute for production Native qualification.
        fresh=self.connected and self.esp.connected and not self.fault
        rd=State.ON if live["output_state_code_v2"]==1 else State.OFF
        if not self.esp.connected: rd=State.UNKNOWN
        path,noncond,ready=applicable_path(self.observation,self.epoch,self.revision)
        return Facts(rd,self.bw,path,fresh,self.independent_control,
                     not self.fault,admitted,noncond,ready)

    async def configure(self,profile=PROFILE):
        async def apply():
            f=await self.facts()
            if not f.fresh or f.rd is not State.OFF or f.bw is not State.OFF or self.pending_path is not None: return False
            # D25: MODE is side-effectful; invalidate old charge-path evidence
            # BEFORE dispatch. Fake deliberately changes physical path.
            self.revision+=1
            self.qualified_settings=False
            self.path=Path.CLOSED
            plan=self.adapter.setup_plan(profile)
            wires=[c.wire for c in plan]
            settings=(usb_apply if self.adapter.transport is Transport.USB else wifi_apply)(wires)
            self.qualified_settings=settings_match(profile,settings,bounds_verified=True,
                                        target_tolerance=.00001,voltage_tolerance=.00001)
            self.trace.append("MODE")
            return self.qualified_settings
        return await self.lock.run(apply)

    async def stop_bw(self):
        self.trace.append("BW_OFF")
        # D24: STOP may change native CDC output even if reply is lost.
        self.revision+=1
        self.adapter.run_plan(False)
        self.bw=State.UNKNOWN if self.fail_bw_off else State.OFF

    async def stop_all(self):
        # In fixture use existing emergency OFF, not normal owner lock.
        # Gather independent routes, so one failure does not skip the other.
        return await asyncio.gather(self.port.request_emergency_off(),self.stop_bw(),return_exceptions=True)

    async def step(self,goal,admitted=True):
        async def execute():
            f=await self.facts(admitted)
            a=next_action(goal,f)
            # Ambiguous path write: do not issue another switch command or ON
            # until independent observation resolves it; stop routes stay live.
            if self.pending_path is not None and a in (Action.OPEN_PATH,Action.CLOSE_PATH,Action.RD_ON,Action.BW_ON):
                a=Action.HOLD
            self.trace.append(a.value)
            if a is Action.RD_OFF: await self.port.request_verified_off()
            elif a is Action.BW_OFF: await self.stop_bw()
            elif a is Action.STOP_ALL: await self.stop_all()
            elif a in (Action.OPEN_PATH,Action.CLOSE_PATH):
                self.revision+=1
                self.path=Path.OPEN if a is Action.OPEN_PATH else Path.CLOSED
                self.pending_path=self.path
                # No implied feedback from command.
            elif a is Action.RD_ON: await self.port.request_verified_on()
            elif a is Action.BW_ON:
                if not self.qualified_settings: return Action.HOLD
                self.adapter.run_plan(True)
                self.bw=State.ON
            assert not (self.esp.rd.fc03(18)[0]==1 and self.bw is State.ON)
            return a
        return await self.lock.run(execute)

    def reconnect(self):
        self.epoch+=1
        self.qualified_settings=False
        self.bw=State.UNKNOWN
        self.observation=None

class Paired(unittest.IsolatedAsyncioTestCase):
    async def test_charge_discharge_charge_both_transports(self):
        for tr in Transport:
            with self.subTest(transport=tr):
                b=Bench(tr)
                self.assertTrue(await b.configure())
                # Existing old OPEN evidence invalid after MODE; no load ON.
                self.assertEqual((await b.facts()).path,Path.UNKNOWN)
                self.assertIs(await b.step("CHARGE"),Action.CLOSE_PATH)
                b.observe_path()
                self.assertIs(await b.step("CHARGE"),Action.RD_ON)
                self.assertEqual(b.esp.rd.fc03(18)[0],1)
                self.assertFalse(await b.configure())
                self.assertIs(await b.step("DISCHARGE"),Action.RD_OFF)
                self.assertEqual(b.esp.rd.fc03(18)[0],0)
                self.assertIs(await b.step("DISCHARGE"),Action.OPEN_PATH)
                # No independent readback -> no BW ON even with accepted command.
                self.assertIs(await b.step("DISCHARGE"),Action.HOLD)
                b.observe_path()
                self.assertIs(await b.step("DISCHARGE"),Action.BW_ON)
                self.assertIs(b.bw,State.ON)
                self.assertFalse(await b.configure())
                self.assertIs(await b.step("CHARGE"),Action.BW_OFF)
                self.assertIs((await b.facts()).path,Path.UNKNOWN)
                self.assertIs(await b.step("CHARGE"),Action.CLOSE_PATH)
                b.observe_path()
                self.assertIs(await b.step("CHARGE"),Action.RD_ON)
                self.assertEqual(b.esp.rd.writes,[(18,1),(18,0),(18,1)])

    async def test_ambiguous_path_write_no_repeat_or_reverse(self):
        b=Bench(); await b.configure()
        self.assertIs(await b.step("DISCHARGE"),Action.OPEN_PATH)
        self.assertIs(await b.step("DISCHARGE"),Action.HOLD)
        self.assertIs(await b.step("CHARGE"),Action.HOLD)
        self.assertFalse(await b.configure())
        b.observe_path(False)
        self.assertIs(await b.step("DISCHARGE"),Action.HOLD)
        b.connected=False
        self.assertIs(await b.step("STOP"),Action.STOP_ALL)
        self.assertEqual(b.trace.count("OPEN_PATH"),1)
        self.assertEqual(b.esp.rd.fc03(18)[0],0)

    async def test_lost_off_and_reconnect(self):
        b=Bench()
        await b.configure()
        await b.step("DISCHARGE"); b.observe_path()
        self.assertIs(await b.step("DISCHARGE"),Action.BW_ON)
        b.fail_bw_off=True
        self.assertIs(await b.step("CHARGE"),Action.BW_OFF)
        self.assertIs(b.bw,State.UNKNOWN)
        self.assertIs(await b.step("CHARGE"),Action.BW_OFF)
        self.assertEqual(b.esp.rd.fc03(18)[0],0)
        b.reconnect()
        self.assertIs(await b.step("CHARGE"),Action.BW_OFF)
        self.assertFalse(await b.configure())
        b.fail_bw_off=False
        await b.step("STOP")
        self.assertIs(b.bw,State.OFF)
        self.assertFalse(b.qualified_settings)
        self.assertIs((await b.facts()).path,Path.UNKNOWN)

    async def test_no_switch_capability_and_stale(self):
        b=Bench()
        b.independent_control=False
        await b.configure()
        self.assertIs(await b.step("DISCHARGE"),Action.HOLD)
        self.assertIs(await b.step("CHARGE"),Action.HOLD)
        b.connected=False
        self.assertIs(await b.step("CHARGE"),Action.STOP_ALL)
        self.assertEqual(b.esp.rd.fc03(18)[0],0)
        self.assertIs(b.bw,State.OFF)

    async def test_emergency_independent_of_existing_lock(self):
        b=Bench()
        await b.configure(); await b.step("CHARGE"); b.observe_path()
        await b.step("CHARGE")
        b.bw=State.ON # injected external conflict, not command from fixture
        async with b.lock:
            result=await asyncio.wait_for(asyncio.create_task(b.stop_all()),timeout=1)
        self.assertEqual(result,[True,None])
        self.assertEqual(b.esp.rd.fc03(18)[0],0)
        self.assertIs(b.bw,State.OFF)

    async def test_emergency_attempts_other_output_on_rd_failure(self):
        b=Bench()
        b.esp.rd.fail_writes=True
        b.bw=State.ON
        result=await b.stop_all()
        self.assertIsInstance(result[0],Exception)
        self.assertIs(b.bw,State.OFF)

    async def test_result_requires_independent_off(self):
        b=Bench()
        l=Limits(3600,1800,3,40,6,80,10)
        e=Exposure(500,400,.5,6,True)
        decision=decide(l,e,DischargeFacts(endpoint=True))
        self.assertEqual(decision.reason,Reason.ENDPOINT)
        b.bw=State.ON
        b.fail_bw_off=True
        await b.step("STOP")
        self.assertIs(finalize(decision,off_proven=b.bw is State.OFF,
                         coverage_valid=True,post_stop_bounds_proven=True),Result.PENDING)
        b.fail_bw_off=False
        await b.step("STOP")
        self.assertIs(finalize(decision,off_proven=b.bw is State.OFF,
                         coverage_valid=True,post_stop_bounds_proven=True),Result.FULL)

    async def test_existing_module_manager_explicit_fixture(self):
        spec=ModuleSpec("bw600","d26_bw600_adapter","d26_bw600_adapter")
        app=SimpleNamespace(bw600_transport=Transport.WIFI,bw600_fixture_active=False)
        manager=ModuleManager((spec,))
        with patch.dict(os.environ,{"RD6018_MODULE_BW600":"0"}):
            self.assertFalse(manager.install("bw600",app))
            self.assertFalse(hasattr(app,"bw600_adapter"))
        with patch.dict(os.environ,{"RD6018_MODULE_BW600":"1"}):
            self.assertTrue(manager.install("bw600",app))
            self.assertTrue(manager.install("bw600",app))
            self.assertIs(app.bw600_adapter.transport,Transport.WIFI)
            app.bw600_fixture_active=True
            with self.assertRaises(RuntimeError): await manager.shutdown(app)
            self.assertTrue(manager.installed("bw600"))
            app.bw600_fixture_active=False
            await manager.shutdown(app)
            self.assertFalse(hasattr(app,"bw600_adapter"))
            self.assertFalse(manager.installed("bw600"))

if __name__=="__main__": unittest.main(verbosity=2)
