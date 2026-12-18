"""Reviewed C20 topology belongs to existing battery SQLite and physical instance."""
import asyncio
import os
import tempfile
import unittest

import database
from battery_registry import init_battery_registry, upsert_battery
from pb_domain import BatteryChemistry, BatteryIdentity, BatteryLifecycle
from runtime.discharge.cc_profiles import BatteryCCSource, CCSelection, Scope, ProfileKind, resolve_cc
from runtime.discharge.cc_registry import get_reviewed_cc_profile, put_reviewed_cc_profile


class ReviewedCCRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.tempdir = tempfile.TemporaryDirectory()
        self.old_db_path = database.DB_PATH
        database.DB_PATH = os.path.join(self.tempdir.name, "registry.db")
        await init_battery_registry()
        self.identity = BatteryIdentity("leoch72", BatteryChemistry.CA_CA, 72)
        await upsert_battery(self.identity, BatteryLifecycle(), updated_at=100)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH = self.old_db_path
        self.tempdir.cleanup()

    async def test_explicit_c20_review_persists_with_same_battery_instance(self):
        self.assertIsNone(await get_reviewed_cc_profile("leoch72"))
        source = BatteryCCSource("leoch72", 72, 6, 12, "GOST-R-53165-2020:C20")
        await put_reviewed_cc_profile(source, reviewed_at=101)
        loaded = await get_reviewed_cc_profile("leoch72")
        self.assertEqual(source, loaded)
        resolved = resolve_cc(loaded, CCSelection(Scope.CELL, ProfileKind.STANDARD))
        self.assertAlmostEqual(resolved.current_a, 3.6)
        self.assertAlmostEqual(resolved.cutoff_v, 1.75)
        # Cosmetic edit keeps physical instance and same profile.
        await upsert_battery(self.identity, updated_at=110)
        self.assertEqual(source, await get_reviewed_cc_profile("leoch72"))

    async def test_replacing_battery_invalidates_review(self):
        source = BatteryCCSource("leoch72", 72, 6, 12, "reviewed-C20")
        await put_reviewed_cc_profile(source)
        await upsert_battery(self.identity, updated_at=120, replace_instance=True)
        self.assertIsNone(await get_reviewed_cc_profile("leoch72"))

    async def test_provisional_cannot_be_authoritative(self):
        provisional = BatteryCCSource("leoch72", 72, 6, 12, "provisional:12V-SLI")
        with self.assertRaises(ValueError):
            await put_reviewed_cc_profile(provisional)
        self.assertIsNone(await get_reviewed_cc_profile("not-registered"))
