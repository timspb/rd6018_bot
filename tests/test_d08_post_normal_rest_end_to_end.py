"""VirtualESP physical OFF -> canonical DONE CAS -> D063 passive SQLite trace.

Linux-only sidecar/lock contract; no physical charger commands in this test.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import aiosqlite

if os.name != "posix":
    raise unittest.SkipTest("D063 uses POSIX fcntl; execute under Python 3.11 Linux")

from tools.rd6018_full_stack_dryrun import VirtualESP, build_port
from application.controller_action_execution import execute_controller_action_batch
from application.main_post_off_rest_receipt import (
    persist_normal_terminal_off_observation, RECEIPT_KEY,
)
from tools.voltage_relaxation_sidecar import PassiveCollector
from tests.test_voltage_relaxation_sidecar import canonical_live


class NormalOffToRestEndToEnd(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "charge_session.json"
        self.esp = VirtualESP()
        self.assertTrue(self.esp.arm_managed())
        self.assertTrue(await self.esp.turn_on())
        self.esp.rd.writes.clear()
        self.port = build_port(self.esp, quarantine=False)
        self.controller = SimpleNamespace(
            current_stage="Done", _v2_trace_session_id="s1",
            _v2_battery_id="b1",
        )
        self.path.write_text(json.dumps({
            "stage": "Done", "profile": "EFB", "completion_kind": "terminal",
            "output_intent": "off", "terminal_session_id": "s1",
            "v2_trace_session_id": "s1", "v2_battery_id": "b1",
            "saved_at": 1000.,
        }))
        self.db = await aiosqlite.connect(":memory:")
        self.addAsyncCleanup(self.db.close)

    async def dispatch(self, *, postoff_callback: bool):
        async def new_native_callback():
            await asyncio.sleep(.01)
            self.esp.publish()
        task = asyncio.create_task(new_native_callback()) if postoff_callback else None
        original = persist_normal_terminal_off_observation
        def persist(*args, **kwargs):
            return original(*args, **kwargs, session_file=self.path)
        try:
            with patch(
                "application.main_post_off_rest_receipt.persist_normal_terminal_off_observation",
                side_effect=persist,
            ), patch(
                "application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",
                .12 if postoff_callback else .005,
            ):
                return await execute_controller_action_batch(
                    {
                        "turn_off": True,
                        "normal_completion_off_proof_required": True,
                        "log_event": "NORMAL_MAIN_ENDPOINT_OFF_REQUESTED",
                    }, await self.esp.get_all_live(),
                    execution_port=self.port, controller=self.controller,
                    battery_v=14.1, current=.2, temp=25., ah=2.,
                    max_stage_current_a=5., recipe_voltage_ceiling_v=17.,
                    notify=lambda *args, **kw: None,
                    log_event=lambda *args: None,
                    logger=logging.getLogger("test:normal-to-rest"),
                    now=lambda: 1001.,
                )
        finally:
            if task is not None:
                await task

    async def test_real_native_off_witness_unlocks_only_passive_done_observer(self):
        await self.dispatch(postoff_callback=True)
        saved = json.loads(self.path.read_text())
        self.assertEqual(saved[RECEIPT_KEY]["off_witness"].split(":")[0],
                         "execution-port-off")
        self.assertIs(saved[RECEIPT_KEY]["postcharge_rest_qualified"], False)
        os.utime(self.path, (1001., 1001.))
        collector = PassiveCollector(session_file=self.path)
        ha = SimpleNamespace(get_all_live=lambda: None)
        from unittest.mock import AsyncMock
        ha.get_all_live = AsyncMock(return_value=canonical_live())
        first = await collector.poll(self.db, ha, now_s=1030.)
        self.assertEqual(first["status"], "sample_written")
        self.assertEqual(first["sample_count"], 1)
        other = await collector.poll(self.db, ha, now_s=1090.)
        self.assertEqual(other["sample_count"], 2)
        query = await self.db.execute(
            "SELECT COUNT(*) FROM voltage_relaxation_samples")
        self.assertEqual((await query.fetchone())[0], 2)
        self.assertEqual(self.esp.rd.writes, [(18, 0)])

    async def test_missing_native_off_confirmation_cannot_create_rest_receipt(self):
        with self.assertRaises(RuntimeError):
            await self.dispatch(postoff_callback=False)
        self.assertNotIn(RECEIPT_KEY, json.loads(self.path.read_text()))
        os.utime(self.path, (1001., 1001.))
        collector = PassiveCollector(session_file=self.path)
        from unittest.mock import AsyncMock
        ha = SimpleNamespace(get_all_live=AsyncMock(return_value=canonical_live()))
        result = await collector.poll(self.db, ha, now_s=1030.)
        self.assertEqual(result["status"], "no_eligible_safe_wait")
        ha.get_all_live.assert_not_awaited()
