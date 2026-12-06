"""D34.39: original SQLite/START-owner positive physical replacement route."""
from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import database
from battery_registry import (
    RecoveryCycleEvidence,get_battery,init_battery_registry,
    list_recovery_cycles,record_recovery_cycle,upsert_battery,
)
from pb_domain import BatteryChemistry,BatteryIdentity,ChargeIntent
from application.battery_physical_replacement import (
    replace_registered_physical_battery,
)


class PhysicalReplacementOwnerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.root=tempfile.TemporaryDirectory()
        self.old_path=database.DB_PATH
        database.DB_PATH=str(Path(self.root.name)/"battery.db")
        await init_battery_registry()
        self.identity=BatteryIdentity("specimen-A",BatteryChemistry.EFB,
                                     72.,"Leoch","EFB")
        await upsert_battery(self.identity,updated_at=100.)
        self.port=SimpleNamespace(_guard_owner_lock=asyncio.Lock())
        self.app=SimpleNamespace(charge_controller=SimpleNamespace(
            is_active=False,_research_sequence_cursor=None))

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.old_path
        self.root.cleanup()

    async def test_explicit_replacement_changes_specimen_not_archive(self):
        from database import get_db
        original=await get_battery(self.identity.battery_id)
        await record_recovery_cycle(RecoveryCycleEvidence(
            battery_id=self.identity.battery_id,started_at=110.,
            completed_at=120.,intent=ChargeIntent.RECOVERY))
        self.assertEqual(len(await list_recovery_cycles(self.identity.battery_id)),1)
        with patch("application.execution_port.get_or_create_execution_port",
                   return_value=self.port):
            changed=await replace_registered_physical_battery(
                self.app,self.identity.battery_id,now_s=200.)
        self.assertNotEqual(original.instance_id,changed.instance_id)
        self.assertEqual(changed.identity,self.identity)
        self.assertEqual(await list_recovery_cycles(self.identity.battery_id),[])
        db=await get_db()
        async with db.execute(
            "SELECT battery_instance_id FROM recovery_cycles "
            "WHERE battery_id=?",(self.identity.battery_id,)) as rows:
            archived=await rows.fetchone()
        self.assertEqual(archived["battery_instance_id"],original.instance_id)

    async def test_active_original_session_blocks_replacement(self):
        original=await get_battery(self.identity.battery_id)
        self.app.charge_controller.is_active=True
        with patch("application.execution_port.get_or_create_execution_port",
                   return_value=self.port):
            with self.assertRaisesRegex(ValueError,"Завершите текущую программу"):
                await replace_registered_physical_battery(
                    self.app,self.identity.battery_id,now_s=200.)
        current=await get_battery(self.identity.battery_id)
        self.assertEqual(original.instance_id,current.instance_id)

    async def test_unknown_battery_cannot_be_silently_created(self):
        with patch("application.execution_port.get_or_create_execution_port",
                   return_value=self.port):
            with self.assertRaisesRegex(ValueError,"не зарегистрирована"):
                await replace_registered_physical_battery(
                    self.app,"unknown",now_s=200.)
        self.assertIsNone(await get_battery("unknown"))


if __name__=="__main__":
    unittest.main()
