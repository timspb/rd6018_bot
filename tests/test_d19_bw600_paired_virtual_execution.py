"""D26/D32 in-repo fake RD6018+BW600+XH handoff through ONE existing lock.

Actual ExecutionPort + VirtualESP behavioral emulator, but BW600 and CDC
are synthetic observations only. No physical device, Tuya, USB, ESPHome
firmware binary, standalone load controller or second owner.
"""
from __future__ import annotations

import asyncio
from unittest import IsolatedAsyncioTestCase
from runtime.discharge.cdc_interlock import (
    OutputState, ChargePath, Request, InterlockFacts,
    PathEvidence, applicable_path, propose_next,
)
from runtime.discharge.bw600_candidate_reader import (
    BW600CandidateReader, CandidateTransport,
)
from tools.rd6018_full_stack_dryrun import VirtualESP, build_port
from tools.rd6018_edge_lease_reference import canonical_edge_limits


class FakePairedRig:
    """One existing RD owner lock, simulated BW state and XH physical witness."""

    def __init__(self, transport):
        self.esp = VirtualESP()
        assert self.esp.arm_managed()
        self.port = build_port(self.esp, quarantine=False)
        self.lock = self.port._guard_owner_lock
        self.reader = BW600CandidateReader(transport, "fake:fx")
        self.bw = OutputState.OFF
        self.path = ChargePath.OPEN
        self.epoch = 1
        self.revision = 0
        self.physical_witness = None
        self.witness_rd_generation = self.esp.generation
        self.pending_switch = None
        self.mode_readback_proven = False
        self.connected = True
        self.unsafe = False
        self.switch_capability_proven = True  # Synthetic: NOT a real FX capability!
        self.failed_bw_off = False
        self.events = []
        self.observe_path()

    def observe_path(self, *, physically_qualified=True):
        self.physical_witness = PathEvidence(
            self.path, self.epoch, self.revision, physically_qualified,
            independent_nonconduction_proven=(
                physically_qualified and self.path is ChargePath.OPEN),
            independently_charge_ready=(
                physically_qualified and self.path is ChargePath.CLOSED),
            reference="fake:independent:physical",
        )
        self.witness_rd_generation = self.esp.generation
        if physically_qualified and self.pending_switch is self.path:
            self.pending_switch = None

    async def facts(self, *, admitted=True):
        live = await self.port.read_live()
        rd = (OutputState.ON if live["output_state_code_v2"] == 1
              else OutputState.OFF)
        if not self.esp.connected:
            rd = OutputState.UNKNOWN
        p, noncond, charge_ready = applicable_path(
            self.physical_witness,
            epoch=self.epoch, revision=self.revision,
        )
        if self.witness_rd_generation != self.esp.generation:
            # An ESP reconnect/reboot changes the source producer epoch.
            # Physical XH proof acquired before it cannot authorize a new ON.
            p, noncond, charge_ready = ChargePath.UNKNOWN, False, False
        native = live.get("_meta", {})
        output_meta = native.get("output_state_code_v2", {})
        current_meta = native.get("current", {})
        native_fresh = all(
            isinstance(meta, dict)
            and meta.get("source") == "esp_native_api"
            and meta.get("status") == "ok"
            and meta.get("native_type") == "SensorState"
            and meta.get("connection_generation") == self.esp.generation
            and isinstance(meta.get("age_s"), (int, float))
            and 0 <= meta["age_s"] <= canonical_edge_limits().control_stale_s
            for meta in (output_meta, current_meta)
        )
        # The synthetic RD state must also respect the existing edge
        # ownership/lease boundary. A reboot, stale Modbus evidence or an
        # expired managed lease cannot be treated as a fresh RD-off grant
        # to the BW/XH branch, even if R18 happens to read zero.
        owner_ready = (
            native_fresh
            and self.esp.managed is True
            and self.esp.autonomous is False
            and self.esp.lease_deadline is not None
            and self.esp.lease_tripped is False
            and self.esp.boot_quarantine is False
            and self.esp.logical_clock < self.esp.lease_deadline
            and self.esp.modbus_age_s <= canonical_edge_limits().control_stale_s
            and self.esp.output_age_s <= canonical_edge_limits().control_stale_s
        )
        return InterlockFacts(
            rd=rd, bw=self.bw, path=p,
            fresh=self.connected and self.esp.connected
            and not self.unsafe and owner_ready,
            independent_switch_control=self.switch_capability_proven,
            safety_ok=not self.unsafe and owner_ready, admitted=admitted,
            nonconducting=noncond,
            charge_path_ready=charge_ready,
        )

    async def fake_mode_change(self, *, action=None, params=None):
        async def perform():
            f = await self.facts()
            if (not f.fresh or not f.safety_ok
                    or f.rd is not OutputState.OFF
                    or f.bw is not OutputState.OFF
                    or self.pending_switch is not None):
                return False
            # Just as D25 warns, MODE can change the physical switch;
            # keep the original contact proof stale.
            self.revision += 1
            self.path = ChargePath.CLOSED
            self.mode_readback_proven = False
            from tests.d32_synthetic_fx_settings import (
                simulated_observed_settings, fake_settings_match,
            )
            parsed = simulated_observed_settings(self.reader, action, params)
            self.mode_readback_proven = fake_settings_match(parsed, action, params)
            self.events.append("MODE_FAKE")
            return self.mode_readback_proven
        return await self.lock.run(perform)

    async def stop_bw(self):
        self.revision += 1
        self.events.append("BW_OFF_FAKE")
        self.bw = (OutputState.UNKNOWN if self.failed_bw_off
                   else OutputState.OFF)

    async def stop_all(self):
        # Emergency RD path must still run if BW OFF fails and vice versa.
        return await asyncio.gather(
            self.port.request_emergency_off(),
            self.stop_bw(),
            return_exceptions=True,
        )

    async def step(self, goal, *, admitted=True):
        # Exercise the actual reusable application adapter, not a local fake
        # decision loop. Physical effects below are the synthetic provider.
        from application.bw600_guarded_operation import (
            advance_paired_existing_owner,
        )
        async def read_facts():
            model_admitted=(admitted and
                (goal!="DISCHARGE" or self.mode_readback_proven))
            return await self.facts(admitted=model_admitted)
        async def dispatch(request):
            self.events.append(request.value)
            if request is Request.RD_OFF:
                await self.port.request_verified_off()
            elif request is Request.BW_OFF:
                await self.stop_bw()
            elif request is Request.STOP_ALL:
                await self.stop_all()
            elif request in (Request.OPEN_PATH, Request.CLOSE_PATH):
                self.revision += 1
                self.path=(ChargePath.OPEN if request is Request.OPEN_PATH
                           else ChargePath.CLOSED)
                self.pending_switch=self.path
            elif request is Request.RD_ON:
                await self.port.request_verified_on()
            elif request is Request.BW_ON:
                self.bw=OutputState.ON
        request=await advance_paired_existing_owner(
            port=self.port,goal=goal,read_facts=read_facts,
            dispatch=dispatch,
            pending_switch=lambda:self.pending_switch is not None,
        )
        if request in (Request.WAIT,Request.HOLD):
            self.events.append(request.value)
        self.assert_exclusive()
        return request

    def assert_exclusive(self):
        assert not (self.esp.rd.fc03(18)[0] == 1
                    and self.bw is OutputState.ON)

    def reconnect(self):
        self.epoch += 1
        self.mode_readback_proven = False
        self.bw = OutputState.UNKNOWN
        self.physical_witness = None


class PairedBW600ExecutionTests(IsolatedAsyncioTestCase):
    async def test_fake_charge_discharge_charge_both_protocols(self):
        for transport in CandidateTransport:
            with self.subTest(transport=transport):
                b = FakePairedRig(transport)
                self.assertTrue(await b.fake_mode_change())
                # Old path evidence is not reusable after MODE.
                self.assertIs((await b.facts()).path, ChargePath.UNKNOWN)
                self.assertIs(await b.step("CHARGE"),Request.CLOSE_PATH)
                b.observe_path()
                self.assertIs(await b.step("CHARGE"),Request.RD_ON)
                self.assertEqual(b.esp.rd.fc03(18)[0],1)
                self.assertFalse(await b.fake_mode_change())
                self.assertIs(await b.step("DISCHARGE"),Request.RD_OFF)
                self.assertIs(await b.step("DISCHARGE"),Request.OPEN_PATH)
                self.assertIs(await b.step("DISCHARGE"),Request.HOLD)
                b.observe_path()
                self.assertIs(await b.step("DISCHARGE"),Request.BW_ON)
                self.assertEqual(b.esp.rd.fc03(18)[0],0)
                self.assertFalse(await b.fake_mode_change())
                self.assertIs(await b.step("CHARGE"),Request.BW_OFF)
                self.assertIs((await b.facts()).path,ChargePath.UNKNOWN)
                self.assertIs(await b.step("CHARGE"),Request.CLOSE_PATH)
                b.observe_path()
                self.assertIs(await b.step("CHARGE"),Request.RD_ON)
                self.assertEqual(b.esp.rd.writes,[(18,1),(18,0),(18,1)])

    async def test_pending_switch_write_cannot_repeat_or_reverse(self):
        b = FakePairedRig(CandidateTransport.USB)
        self.assertTrue(await b.fake_mode_change())
        self.assertIs(await b.step("DISCHARGE"),Request.OPEN_PATH)
        self.assertIs(await b.step("DISCHARGE"),Request.HOLD)
        self.assertIs(await b.step("CHARGE"),Request.HOLD)
        self.assertFalse(await b.fake_mode_change())
        b.observe_path(physically_qualified=False)
        self.assertIs(await b.step("DISCHARGE"),Request.HOLD)
        b.connected = False
        self.assertIs(await b.step("STOP"),Request.STOP_ALL)
        self.assertEqual(b.events.count("OPEN_PATH"),1)
        self.assertEqual(b.esp.rd.fc03(18)[0],0)

    async def test_bw_off_lost_and_reconnect_never_auto_enable(self):
        b = FakePairedRig(CandidateTransport.WIFI)
        self.assertTrue(await b.fake_mode_change())
        self.assertIs(await b.step("DISCHARGE"),Request.OPEN_PATH)
        b.observe_path()
        self.assertIs(await b.step("DISCHARGE"),Request.BW_ON)
        b.failed_bw_off = True
        self.assertIs(await b.step("CHARGE"),Request.BW_OFF)
        self.assertIs(b.bw,OutputState.UNKNOWN)
        self.assertIs(await b.step("CHARGE"),Request.BW_OFF)
        self.assertEqual(b.esp.rd.fc03(18)[0],0)
        b.reconnect()
        self.assertIs(await b.step("CHARGE"),Request.BW_OFF)
        self.assertFalse(await b.fake_mode_change())
        b.failed_bw_off=False
        await b.step("STOP")
        self.assertIs(b.bw,OutputState.OFF)
        self.assertFalse(b.mode_readback_proven)
        self.assertIs((await b.facts()).path,ChargePath.UNKNOWN)

    async def test_emergency_off_attempts_both_with_rd_modbus_failure(self):
        b=FakePairedRig(CandidateTransport.USB)
        b.esp.rd.fail_writes=True
        b.bw=OutputState.ON
        result=await b.stop_all()
        self.assertIsInstance(result[0],Exception)
        self.assertIsNone(result[1])
        self.assertIs(b.bw,OutputState.OFF)
        self.assertEqual(b.esp.rd.fc03(18)[0],0)

    async def test_emergency_bypasses_existing_serial_lock_and_is_bounded(self):
        b=FakePairedRig(CandidateTransport.USB)
        self.assertTrue(await b.fake_mode_change())
        self.assertIs(await b.step("CHARGE"),Request.CLOSE_PATH)
        b.observe_path()
        self.assertIs(await b.step("CHARGE"),Request.RD_ON)
        b.bw=OutputState.ON  # Inject unsafe external conflict, not dispatched.
        async with b.lock:
            receipt=await asyncio.wait_for(
                asyncio.create_task(b.stop_all()),timeout=2)
        self.assertEqual(receipt,[True,None])
        self.assertEqual(b.esp.rd.fc03(18)[0],0)
        self.assertIs(b.bw,OutputState.OFF)
