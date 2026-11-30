"""D32 A6-partial: composed mixed recipe software dry-run with REAL RD port.

Exercise the existing immutable recipe runner, SQLite D08 budget journal,
GuardExecutionOwnerLock-bound ExecutionPort/VirtualESP, and the existing
synthetic BW600/XH paired fixture together. Never actuates real equipment;
not the exact ESPHome firmware binary or real FX/XH electrical acceptance.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database
from runtime.charge.programs.recipe_dispatch import ActionReceipt
from runtime.charge.programs.recipe_runner import RunnerState, tick, confirm
from runtime.charge.programs.recipe_runner_store import save_runner, load_runner
from runtime.discharge.mixed_budget import project
from runtime.discharge.cdc_interlock import OutputState, ChargePath, Request
from runtime.discharge.bw600_candidate_reader import CandidateTransport
from application.recovery_budget_store import (
    create_budget, reserve_budget, settle_budget, read_budget,
)
from tests.test_d19_bw600_paired_virtual_execution import FakePairedRig
from tests.test_d27_mixed_recipe_budget_preview import (
    fixture, proposal, dual_off,
)


async def fake_both_off_with_new_independent_path_witness(rig):
    """Explicit test-only observation after every path-affecting fake STOP."""
    for _ in range(5):
        action = await rig.step("REST")
        if action in (Request.OPEN_PATH, Request.BW_OFF, Request.RD_OFF):
            # Physical evidence is SYNTHETIC and must be freshly injected;
            # neither command reply nor a mode status creates it.
            rig.observe_path()
            continue
        if action is Request.WAIT:
            facts = await rig.facts()
            assert facts.rd is OutputState.OFF
            assert facts.bw is OutputState.OFF
            assert facts.path is ChargePath.OPEN
            assert facts.nonconducting is True
            return True
        return False
    return False


class ComposedMixedA6PartialTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = database.DB_PATH
        database.DB_PATH = str(Path(self.tmp.name) / "existing.db")

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH = self.old_db
        self.tmp.cleanup()

    async def test_full_reviewed_sequence_cc_on_both_candidate_transports(self):
        for transport in CandidateTransport:
            with self.subTest(transport=transport):
                # Each transport is an independent battery review / session.
                recipe, original = fixture("cc")
                from dataclasses import replace
                ident = replace(original.plan.identity,
                    session_id="mixed:" + transport.value,
                    battery_id="battery:" + transport.value)
                original = replace(original,
                    plan=replace(original.plan, identity=ident))
                rig = FakePairedRig(transport)
                revision, ledger = await create_budget(original)
                runner = RunnerState(budget_identity=ident)
                state_file = Path(self.tmp.name) / (transport.value + ".json")

                # Recipe opens with OFF, not physical ON. This positive
                # receipt is deliberately fixture-injected, NOT hardware.
                first = tick(recipe, runner, now_s=0, measurements={})
                self.assertEqual(first.command.operation, "off")
                self.assertTrue(await fake_both_off_with_new_independent_path_witness(rig))
                runner = confirm(first.state, ActionReceipt(
                    first.command.action_id, True, True, True), confirmed_at_s=0)

                # Reserve the entire through-OFF load envelope in the
                # SAME SQLite revision journal BEFORE any fake BW ON.
                load_step = tick(recipe, runner, now_s=1, measurements={})
                self.assertEqual(load_step.command.operation, "load_cc")
                load_reservation = proposal(recipe, 1, 1)
                self.assertEqual(load_step.command.action_id,
                                 load_reservation.operation_id)
                revision, ledger = await reserve_budget(ident, revision, load_reservation)
                save_runner(state_file, recipe, load_step.state)
                self.assertEqual(load_runner(state_file, recipe), load_step.state)
                self.assertEqual((await read_budget(ident)), (revision, ledger))
                self.assertTrue(tick(recipe, load_step.state, now_s=2,
                                     measurements={}).blocked)

                # MODE changes XH revision. BW ON remains denied until
                # separately injected independent OPEN-path witness.
                self.assertTrue(await rig.fake_mode_change(
                    action=recipe.steps[1]["action"],
                    params=recipe.steps[1]["params"]))
                self.assertIs((await rig.facts()).path, ChargePath.UNKNOWN)
                self.assertIs(await rig.step("DISCHARGE"), Request.OPEN_PATH)
                self.assertIs(await rig.step("DISCHARGE"), Request.HOLD)
                rig.observe_path()
                self.assertIs(await rig.step("DISCHARGE"), Request.BW_ON)
                self.assertEqual(rig.esp.rd.fc03(18)[0], 0)
                runner = confirm(load_step.state, ActionReceipt(
                    load_step.command.action_id, True, True, False),
                    confirmed_at_s=1)

                end_load = tick(recipe, runner, now_s=62, measurements={})
                self.assertEqual(end_load.command.operation, "off")
                self.assertTrue(await fake_both_off_with_new_independent_path_witness(rig))
                revision, ledger = await settle_budget(
                    ident, revision, dual_off(load_reservation, 63))
                self.assertIsNone(ledger.invalid_reason)
                runner = confirm(end_load.state, ActionReceipt(
                    end_load.command.action_id, True, True, True), confirmed_at_s=63)

                # Charge uses real software RD ExecutionPort/VirtualESP,
                # NOT a second charge controller. Hardware U/I programming
                # is intentionally not simulated by this D26 fake.
                charge_step = tick(recipe, runner, now_s=64, measurements={})
                self.assertEqual(charge_step.command.operation, "set")
                charge_reservation = proposal(recipe, 3, 64)
                revision, ledger = await reserve_budget(
                    ident, revision, charge_reservation)
                self.assertEqual((await read_budget(ident)), (revision, ledger))
                self.assertIs(await rig.step("CHARGE"), Request.CLOSE_PATH)
                self.assertIs(await rig.step("CHARGE"), Request.HOLD)
                rig.observe_path()
                self.assertIs(await rig.step("CHARGE"), Request.RD_ON)
                self.assertEqual(rig.esp.rd.fc03(18)[0], 1)
                self.assertIs(rig.bw, OutputState.OFF)
                runner = confirm(charge_step.state, ActionReceipt(
                    charge_step.command.action_id, True, True, False),
                    confirmed_at_s=64)

                end_charge = tick(recipe, runner, now_s=125, measurements={})
                self.assertEqual(end_charge.command.operation, "off")
                self.assertTrue(await fake_both_off_with_new_independent_path_witness(rig))
                revision, ledger = await settle_budget(
                    ident, revision, dual_off(charge_reservation, 126))
                self.assertIsNone(ledger.invalid_reason)
                runner = confirm(end_charge.state, ActionReceipt(
                    end_charge.command.action_id, True, True, True),
                    confirmed_at_s=126)
                terminal = tick(recipe, runner, now_s=127, measurements={})
                self.assertTrue(terminal.state.terminal_pending)
                self.assertTrue(await fake_both_off_with_new_independent_path_witness(rig))
                runner = confirm(terminal.state, ActionReceipt(
                    terminal.command.action_id, True, True, True),
                    confirmed_at_s=127)
                self.assertTrue(runner.completed)
                self.assertEqual((await read_budget(ident)), (revision, ledger))
                self.assertIsNone(ledger.pending)
                booked = project(ledger, recipe)
                self.assertGreater(booked["charge"].ah, 0)
                self.assertGreater(booked["discharge"].ah, 0)
                self.assertEqual(rig.esp.rd.fc03(18)[0], 0)
                self.assertIs(rig.bw, OutputState.OFF)

    async def test_lost_bw_off_prevents_later_charge_reservation_and_on(self):
        recipe, initial = fixture("cc")
        rig = FakePairedRig(CandidateTransport.WIFI)
        ident = initial.plan.identity
        revision, _ = await create_budget(initial)
        p = proposal(recipe, 1, 1)
        revision, _ = await reserve_budget(ident, revision, p)
        self.assertTrue(await rig.fake_mode_change())
        self.assertIs(await rig.step("DISCHARGE"), Request.OPEN_PATH)
        rig.observe_path()
        self.assertIs(await rig.step("DISCHARGE"), Request.BW_ON)
        rig.failed_bw_off = True
        self.assertFalse(await fake_both_off_with_new_independent_path_witness(rig))
        self.assertIs(rig.bw, OutputState.UNKNOWN)
        # The correct next action is a request, never a physical OFF proof.
        failed = dual_off(p, 63)
        from dataclasses import replace
        failed = replace(failed, verified_off=False, dual=None)
        revision, ledger = await settle_budget(ident, revision, failed)
        self.assertIsNotNone(ledger.invalid_reason)
        self.assertEqual((await read_budget(ident)), (revision, ledger))
        with self.assertRaises(ValueError):
            await reserve_budget(ident, revision, proposal(recipe, 3, 64))
        self.assertEqual(rig.esp.rd.fc03(18)[0], 0)
        self.assertNotIn("RD_ON", rig.events)

    async def test_replayed_dual_off_witness_cannot_settle_second_action(self):
        recipe, initial = fixture("cc")
        ident = initial.plan.identity
        revision, _ = await create_budget(initial)
        first = proposal(recipe, 1, 1)
        revision, _ = await reserve_budget(ident, revision, first)
        first_receipt = dual_off(first, 63)
        revision, ledger = await settle_budget(ident, revision, first_receipt)
        self.assertIsNone(ledger.invalid_reason)
        second = proposal(recipe, 3, 64)
        revision, _ = await reserve_budget(ident, revision, second)
        from dataclasses import replace
        second_receipt = dual_off(second, 126)
        second_receipt = replace(second_receipt,
            dual=replace(second_receipt.dual,
                         bw_reference=first_receipt.dual.bw_reference))
        revision, ledger = await settle_budget(ident, revision, second_receipt)
        self.assertIsNotNone(ledger.invalid_reason)
        with self.assertRaises(ValueError):
            await reserve_budget(ident, revision, proposal(recipe, 3, 130))


    async def test_cc_cp_cr_both_transports_require_mode_matched_to_review(self):
        # The immutable mixed recipe/ledger, NOT WiFi RUN or USB ACK, supplies
        # the expected target and mode. The test is fake source evidence only.
        from dataclasses import replace
        for mode in ("cc", "cp", "cr"):
            for transport in CandidateTransport:
                with self.subTest(mode=mode, transport=transport.value):
                    recipe, ledger = fixture(mode, include_charge=False)
                    ident = replace(ledger.plan.identity,
                                    session_id=f"synthetic:{mode}:{transport.value}",
                                    battery_id=f"synthetic:b:{mode}:{transport.value}")
                    ledger = replace(
                        ledger, plan=replace(ledger.plan, identity=ident))
                    rig = FakePairedRig(transport)
                    revision, _ = await create_budget(ledger)
                    planned = proposal(recipe, 1, 1)
                    revision, booked = await reserve_budget(ident, revision, planned)
                    self.assertEqual(booked.pending, planned)
                    self.assertEqual(rig.esp.rd.writes, [])
                    self.assertTrue(await rig.fake_mode_change(
                        action=recipe.steps[1]["action"],
                        params=recipe.steps[1]["params"]))
                    self.assertIs(await rig.step("DISCHARGE"), Request.OPEN_PATH)
                    self.assertIs(await rig.step("DISCHARGE"), Request.HOLD)
                    rig.observe_path()
                    self.assertIs(await rig.step("DISCHARGE"), Request.BW_ON)
                    self.assertEqual(rig.esp.rd.fc03(18)[0], 0)
                    self.assertTrue(
                        await fake_both_off_with_new_independent_path_witness(rig))
                    revision, closed = await settle_budget(
                        ident, revision, dual_off(planned, 63))
                    self.assertIsNone(closed.invalid_reason)
                    self.assertEqual(await read_budget(ident), (revision, closed))
                    self.assertEqual(rig.esp.rd.writes, [])

    async def test_mismatched_fake_readback_refuses_load_even_if_mode_selected(self):
        from dataclasses import replace
        recipe, ledger = fixture("cc", include_charge=False)
        rig = FakePairedRig(CandidateTransport.WIFI)
        # Explicitly corrupt the independently observed settings after
        # constructing the expected target. Do not weaken preflight checks.
        original = rig.reader.parse
        def inject_wrong_current(*args, **kwargs):
            candidate = original(*args, **kwargs)
            return replace(candidate, settings=replace(
                candidate.settings, target=candidate.settings.target + 1.0))
        with patch.object(rig.reader, "parse", side_effect=inject_wrong_current):
            self.assertFalse(await rig.fake_mode_change(
                action=recipe.steps[1]["action"],
                params=recipe.steps[1]["params"]))
        self.assertFalse(rig.mode_readback_proven)
        self.assertIs(await rig.step("DISCHARGE"), Request.OPEN_PATH)
        rig.observe_path()
        self.assertIs(await rig.step("DISCHARGE"), Request.HOLD)
        self.assertIs(rig.bw, OutputState.OFF)
        self.assertEqual(rig.esp.rd.writes, [])

    async def test_unknown_esp_lease_never_allows_even_fake_mode_write(self):
        rig = FakePairedRig(CandidateTransport.USB)
        rig.esp.tick(900)
        self.assertTrue(rig.esp.managed)
        self.assertTrue(rig.esp.lease_tripped)
        self.assertFalse((await rig.facts()).fresh)
        self.assertFalse(await rig.fake_mode_change())
        self.assertEqual(rig.events, [])
        self.assertIs(rig.bw, OutputState.OFF)
        self.assertEqual(rig.esp.rd.fc03(18)[0], 0)


    async def test_crash_after_reservation_cannot_auto_resume_pending_load(self):
        """Pending durable proposal survives restart; no second ON command."""
        recipe, initial = fixture("cc", include_charge=False)
        ident = initial.plan.identity
        revision, _ = await create_budget(initial)
        first = tick(recipe, RunnerState(), now_s=0, measurements={})
        ready = confirm(first.state, ActionReceipt(
            first.command.action_id, True, True, True), confirmed_at_s=0)
        pending = tick(recipe, ready, now_s=1, measurements={})
        self.assertEqual(pending.command.operation, "load_cc")
        reserved = proposal(recipe, 1, 1)
        revision, _ = await reserve_budget(ident, revision, reserved)
        state_file = Path(self.tmp.name) / "restarted_pending.json"
        save_runner(state_file, recipe, pending.state)

        rig = FakePairedRig(CandidateTransport.WIFI)
        rig.esp.power_cycle()
        rig.reconnect()
        restored = load_runner(state_file, recipe)
        self.assertEqual(restored, pending.state)
        self.assertTrue(tick(recipe, restored, now_s=2, measurements={}).blocked)
        with self.assertRaises(ValueError):
            await reserve_budget(ident, revision, reserved)
        self.assertIs(await rig.step("DISCHARGE"), Request.STOP_ALL)
        self.assertIs(rig.bw, OutputState.OFF)
        self.assertNotIn("BW_ON", rig.events)
        self.assertNotIn("RD_ON", rig.events)
        self.assertEqual((await read_budget(ident))[1].pending, reserved)

    async def test_rd_lease_expiry_does_not_physically_switch_off_bw600(self):
        """Document the dangerous limit of the *real* RD-only ESP lease."""
        rig = FakePairedRig(CandidateTransport.USB)
        self.assertTrue(await rig.fake_mode_change())
        self.assertIs(await rig.step("DISCHARGE"), Request.OPEN_PATH)
        rig.observe_path()
        self.assertIs(await rig.step("DISCHARGE"), Request.BW_ON)
        self.assertIs(rig.bw, OutputState.ON)
        # Simulate bot outage: no further step() after the ESP deadline.
        rig.esp.tick(900)
        self.assertEqual(rig.esp.rd.fc03(18)[0], 0)
        self.assertTrue(rig.esp.managed)
        self.assertTrue(rig.esp.lease_tripped)
        self.assertIs(rig.bw, OutputState.ON,
            "RD's physical OFF by ESP is NOT a BW600 local OFF mechanism")
        # If BOT is alive, it can request independent STOP paths, but this
        # does not establish a physical OFF latency during network loss.
        self.assertIs(await rig.step("DISCHARGE"), Request.STOP_ALL)
        self.assertIs(rig.bw, OutputState.OFF)
        self.assertEqual(rig.esp.rd.fc03(18)[0], 0)
