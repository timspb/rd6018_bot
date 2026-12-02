"""Selected-battery readout from the real existing passive SAFE_WAIT journal."""
import unittest

import aiosqlite

from application.service_relaxation_query import latest_relaxation_by_battery
from runtime.charge.observability.voltage_relaxation import VoltageRelaxationRecorder
from runtime.ui.telegram.service_program_view import format_relaxation_summary
from tests.test_voltage_relaxation import context,sample


class SelectedBatteryRelaxationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db=await aiosqlite.connect(":memory:")
        self.addAsyncCleanup(self.db.close)
        self.recorder=VoltageRelaxationRecorder()

    async def test_missing_optional_journal_is_unknown_not_qualified_rest(self):
        self.assertIsNone(await latest_relaxation_by_battery(
            "test-battery",db=self.db))
        rendered=format_relaxation_summary(None)
        self.assertIn("нет наблюдений",rendered)
        self.assertNotIn("REST готов",rendered)
        with self.assertRaises(ValueError):
            await latest_relaxation_by_battery("",db=self.db)

    async def test_real_separate_d063_file_is_read_only_without_main_db_mutation(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import database
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"voltage_relaxation.db"
            with patch.object(database,"DB_PATH",str(Path(temp)/"rd6018.db")):
                self.assertIsNone(await latest_relaxation_by_battery("test-battery"))
                self.assertFalse(path.exists())
                self.assertFalse((Path(temp)/"rd6018.db").exists())
                async with aiosqlite.connect(path) as real_db:
                    recorder=VoltageRelaxationRecorder()
                    for elapsed in range(0,901,60):
                        await recorder.observe(real_db,**context(
                            live=sample(v=13.5-0.001*(elapsed/60)),
                            now=1000+elapsed))
                before=path.read_bytes()
                result=await latest_relaxation_by_battery("test-battery")
                self.assertEqual(result.sample_count,16)
                self.assertIsNotNone(result.early_slope_mv_min)
                self.assertFalse(result.qualified_capacity_rest)
                self.assertEqual(path.read_bytes(),before)
                self.assertFalse((Path(temp)/"rd6018.db").exists())

    async def test_existing_real_recorder_data_is_shown_by_selected_battery(self):
        for elapsed in range(0,3601,60):
            await self.recorder.observe(self.db,**context(
                live=sample(v=13.5 - 0.001*(elapsed/60)),
                now=1000+elapsed))
        result=await latest_relaxation_by_battery(
            "test-battery",db=self.db)
        self.assertIsNotNone(result)
        self.assertEqual(result.battery_id,"test-battery")
        self.assertEqual(result.sample_count,61)
        self.assertEqual(result.observed_span_s,3600.)
        self.assertAlmostEqual(result.early_slope_mv_min,-1.,places=3)
        self.assertAlmostEqual(result.late_slope_mv_min,-1.,places=3)
        self.assertFalse(result.qualified_capacity_rest)
        text=format_relaxation_summary(result)
        self.assertIn("5–15 мин",text)
        self.assertIn("-1.000 мВ/мин",text)
        self.assertIn("непрерывной изоляции",text)
        self.assertNotIn("CAPACITY готов",text)
        self.assertIsNone(await latest_relaxation_by_battery(
            "another-battery",db=self.db))

    async def test_interrupted_observation_is_not_conflated_with_continuous_rest(self):
        for elapsed in (0,60,120,180):
            await self.recorder.observe(self.db,**context(
                now=1000+elapsed))
        await self.recorder.observe(self.db,**context(
            now=2000))
        result=await latest_relaxation_by_battery("test-battery",db=self.db)
        self.assertIsNotNone(result)
        self.assertLess(result.sample_count,5)
        self.assertIsNone(result.early_slope_mv_min)
        self.assertIsNone(result.late_slope_mv_min)
        self.assertFalse(result.qualified_capacity_rest)
        self.assertIn("недостаточно измерений",format_relaxation_summary(result))


if __name__=="__main__":
    unittest.main()
