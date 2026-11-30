"""D32 regression: paired BOT/VirtualESP/BW600/XH fail-closed transitions.

All electrical states are synthetic. Does not certify the installed ESPHome
firmware, real BW600-FX or XH board, or physical STOP latency.
"""
from dataclasses import replace
import unittest

from runtime.discharge.bw600_candidate_reader import CandidateTransport
from runtime.discharge.cdc_interlock import (
    ChargePath, OutputState, Request, InterlockFacts,
    applicable_path, propose_next,
)
from tests.test_d19_bw600_paired_virtual_execution import FakePairedRig


class D32PairedFailureMatrix(unittest.IsolatedAsyncioTestCase):
    async def test_unknown_path_never_permits_new_on(self):
        for goal in ("CHARGE", "DISCHARGE"):
            b = FakePairedRig(CandidateTransport.USB)
            for admitted in (False, True):
                with self.subTest(goal=goal, admitted=admitted):
                    b.physical_witness = None
                    f = await b.facts(admitted=admitted)
                    decision = propose_next(goal, f)
                    self.assertNotIn(decision, (Request.RD_ON, Request.BW_ON))
                    self.assertEqual(b.esp.rd.fc03(18)[0], 0)
                    self.assertIs(b.bw, OutputState.OFF)

    async def test_unqualified_xh_after_mode_change_does_not_enable(self):
        b = FakePairedRig(CandidateTransport.USB)
        self.assertTrue(await b.fake_mode_change())
        f = await b.facts()
        self.assertIs(f.path, ChargePath.UNKNOWN)
        self.assertIsNot(propose_next("CHARGE", f), Request.RD_ON)
        b.observe_path(physically_qualified=False)
        f = await b.facts()
        self.assertIs(f.path, ChargePath.UNKNOWN)
        self.assertIsNot(propose_next("CHARGE", f), Request.RD_ON)

    async def test_no_independent_switch_control_blocks_a_new_load(self):
        b = FakePairedRig(CandidateTransport.USB)
        b.switch_capability_proven = False
        b.path = ChargePath.CLOSED
        b.observe_path()
        decision = await b.step("DISCHARGE")
        self.assertIs(decision, Request.HOLD)
        self.assertEqual(b.esp.rd.fc03(18)[0], 0)
        self.assertIs(b.bw, OutputState.OFF)

    async def test_unsafe_or_stale_requests_stop_both_without_new_on(self):
        for fault in ("connected", "unsafe"):
            for transport in CandidateTransport:
                with self.subTest(fault=fault, transport=transport):
                    b = FakePairedRig(transport)
                    setattr(b, fault, False if fault == "connected" else True)
                    decision = await b.step("DISCHARGE")
                    self.assertIs(decision, Request.STOP_ALL)
                    self.assertEqual(b.esp.rd.fc03(18)[0], 0)
                    self.assertIs(b.bw, OutputState.OFF)

    async def test_unknown_bw_state_after_failed_off_never_switches_on_rd(self):
        b = FakePairedRig(CandidateTransport.WIFI)
        b.bw = OutputState.UNKNOWN
        b.failed_bw_off = True
        for _ in range(3):
            decision = await b.step("CHARGE")
            self.assertIs(decision, Request.BW_OFF)
            self.assertEqual(b.esp.rd.fc03(18)[0], 0)
        self.assertIs(b.bw, OutputState.UNKNOWN)

    async def test_stale_path_evidence_after_reconnect_never_grants_on(self):
        b = FakePairedRig(CandidateTransport.USB)
        self.assertTrue(await b.fake_mode_change())
        b.observe_path()
        self.assertIs((await b.facts()).path, ChargePath.CLOSED)
        b.reconnect()
        self.assertIs((await b.facts()).path, ChargePath.UNKNOWN)
        for goal in ("CHARGE", "DISCHARGE", "REST"):
            self.assertNotIn(propose_next(goal, await b.facts()),
                             (Request.RD_ON, Request.BW_ON))

    async def test_after_stop_requested_new_start_requires_new_admission(self):
        b = FakePairedRig(CandidateTransport.WIFI)
        self.assertTrue(await b.fake_mode_change())
        b.observe_path()
        self.assertIs(await b.step("CHARGE"), Request.RD_ON)
        self.assertIs(await b.step("STOP"), Request.RD_OFF)
        self.assertEqual(b.esp.rd.fc03(18)[0], 0)
        next_action = propose_next("CHARGE", await b.facts(admitted=False))
        self.assertIsNot(next_action, Request.RD_ON)
        self.assertIsNot(next_action, Request.BW_ON)


    async def test_edge_managed_lease_expiry_does_not_make_bw_safe_by_r18_zero(self):
        b = FakePairedRig(CandidateTransport.USB)
        self.assertTrue(b.esp.managed)
        self.assertEqual(b.esp.lease_deadline, 900.0)
        b.esp.tick(899.0)
        self.assertTrue((await b.facts()).fresh)
        b.esp.tick(1.0)
        self.assertTrue(b.esp.managed)
        self.assertTrue(b.esp.lease_tripped)
        self.assertFalse(b.esp.renew_managed())
        self.assertEqual(b.esp.rd.fc03(18)[0], 0)
        f = await b.facts()
        self.assertFalse(f.fresh)
        self.assertIs(propose_next("DISCHARGE", f), Request.STOP_ALL)
        self.assertIs(propose_next("CHARGE", f), Request.STOP_ALL)
        # Firmware lease expiry stops only RD's own output. It is NOT proof
        # that a separately powered BW600 load has physically stopped.
        b.bw = OutputState.UNKNOWN
        self.assertIs((await b.facts()).bw, OutputState.UNKNOWN)

    async def test_stale_edge_modbus_telemetry_blocks_bw_start(self):
        b = FakePairedRig(CandidateTransport.WIFI)
        b.esp.modbus_age_s = 21.0
        f = await b.facts()
        self.assertFalse(f.fresh)
        self.assertIs(propose_next("DISCHARGE", f), Request.STOP_ALL)
        self.assertEqual(b.esp.rd.writes, [])

    async def test_shared_supply_power_cycle_with_rd_boot_on_blocks_bw(self):
        b = FakePairedRig(CandidateTransport.USB)
        b.esp.rd.registers[68] = 1  # Synthetic RD Boot Power ON
        b.esp.power_cycle()
        self.assertEqual(b.esp.rd.fc03(18)[0], 1)
        self.assertTrue(b.esp.managed)
        self.assertTrue(b.esp.lease_tripped)
        self.assertTrue(b.esp.boot_quarantine)
        f = await b.facts()
        self.assertFalse(f.fresh)
        self.assertIs(f.rd, OutputState.ON)
        self.assertIs(propose_next("DISCHARGE", f), Request.STOP_ALL)
        self.assertIs(b.bw, OutputState.OFF)

    async def test_autonomous_edge_authority_cannot_be_treated_as_managed_off(self):
        b = FakePairedRig(CandidateTransport.WIFI)
        b.esp.managed = False
        b.esp.autonomous = True
        b.esp.publish()
        f = await b.facts()
        self.assertFalse(f.fresh)
        self.assertIs(propose_next("DISCHARGE", f), Request.STOP_ALL)
        self.assertIs(propose_next("CHARGE", f), Request.STOP_ALL)

    async def test_reboot_epoch_needs_new_managed_lease_and_xh_proof(self):
        b = FakePairedRig(CandidateTransport.USB)
        self.assertTrue(await b.fake_mode_change())
        b.observe_path()
        self.assertIs((await b.facts()).path, ChargePath.CLOSED)
        b.esp.reboot()
        b.reconnect()
        f = await b.facts()
        self.assertFalse(f.fresh)
        self.assertIs(f.path, ChargePath.UNKNOWN)
        self.assertIs(propose_next("CHARGE", f), Request.STOP_ALL)
        self.assertEqual(b.esp.rd.fc03(18)[0], 0)


    async def test_esp_native_generation_requires_fresh_callback_and_xh_requalification(self):
        b=FakePairedRig(CandidateTransport.USB)
        initial=await b.facts()
        self.assertTrue(initial.fresh)
        self.assertIs(initial.path,ChargePath.OPEN)
        old_epoch=b.esp.generation
        b.esp.connect()
        self.assertEqual(b.esp.generation,old_epoch+1)
        stale=await b.facts()
        self.assertFalse(stale.fresh)
        self.assertIs(stale.path,ChargePath.UNKNOWN)
        self.assertIs(propose_next("DISCHARGE",stale),Request.STOP_ALL)

        # One fresh Native source is NOT a new XH electrical witness.
        b.esp.publish_control_readback()
        refreshed=await b.facts()
        self.assertTrue(refreshed.fresh)
        self.assertIs(refreshed.path,ChargePath.UNKNOWN)
        self.assertNotIn(propose_next("DISCHARGE",refreshed),
                         (Request.RD_ON,Request.BW_ON))

        b.observe_path()  # Explicitly injected synthetic independent XH proof.
        qualified=await b.facts()
        self.assertIs(qualified.path,ChargePath.OPEN)
        self.assertTrue(qualified.fresh)
        self.assertFalse(b.mode_readback_proven)
        self.assertIs(await b.step("DISCHARGE"),Request.HOLD)
        self.assertEqual(b.esp.rd.writes,[])
