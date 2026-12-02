"""Real SQLite charge-history projection: no second recorder or session owner."""
import unittest

import aiosqlite

from application.service_charge_trace_query import (
    latest_trace_sessions_for_battery,
)
from runtime.ui.telegram.service_program_view import format_charge_trace_history


class ChargeTraceHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db=await aiosqlite.connect(":memory:")
        self.addAsyncCleanup(self.db.close)

    async def test_optional_missing_table_has_no_fabricated_session(self):
        self.assertEqual(await latest_trace_sessions_for_battery(
            "battery-a",db=self.db),[])
        message=format_charge_trace_history("battery-a",[])
        self.assertIn("Нет записей",message)
        self.assertNotIn("полный заряд подтвержден",message)
        with self.assertRaises(ValueError):
            await latest_trace_sessions_for_battery("",db=self.db)
        with self.assertRaises(ValueError):
            await latest_trace_sessions_for_battery("battery-a",db=self.db,limit=500)

    async def test_actual_trace_selects_last_three_per_battery_before_limit(self):
        await self.db.execute(
            "CREATE TABLE recovery_trace_points ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "session_id TEXT,battery_id TEXT,started_at REAL,timestamp_s REAL,"
            "stage TEXT,voltage_v REAL,current_a REAL,temp_c REAL,"
            "output_on INTEGER,target_voltage_v REAL,is_cv INTEGER,is_cc INTEGER)")
        async def sample(session,battery,timestamp,voltage,stage,output=1):
            await self.db.execute(
                "INSERT INTO recovery_trace_points ("
                "session_id,battery_id,started_at,timestamp_s,stage,"
                "voltage_v,current_a,temp_c,output_on,target_voltage_v,is_cv,is_cc)"
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (session,battery,timestamp-60,timestamp,stage,
                 voltage,0.22,23.,output,14.84,1,0))
        await sample("s-a","battery-a",1_700_000_000.,14.1,"Main Charge")
        await sample("s-a","battery-a",1_700_000_060.,14.7,"Main Charge")
        await sample("s-b","battery-a",1_700_000_120.,14.8,"Mix Mode")
        await sample("x-1","battery-b",1_700_000_300.,17.,"Other")
        await self.db.commit()
        selected=await latest_trace_sessions_for_battery(
            "battery-a",db=self.db,limit=1)
        self.assertEqual(len(selected),1)
        self.assertEqual(selected[0]["last_stage"],"Mix Mode")
        self.assertEqual(selected[0]["sample_count"],1)
        all_a=await latest_trace_sessions_for_battery("battery-a",db=self.db)
        self.assertEqual(len(all_a),2)
        self.assertEqual(all_a[1]["sample_count"],2)
        self.assertEqual(all_a[1]["last_voltage_v"],14.7)
        self.assertEqual(all_a[1]["cv_reported_on_sample_count"],2)
        self.assertEqual(all_a[1]["max_observed_temp_c"],23.)
        self.assertIn("не независимая квалификация Native CV",
                      format_charge_trace_history("battery-a",all_a))
        self.assertIn("Максимальная зарегистрированная T: 23.0",
                      format_charge_trace_history("battery-a",all_a))
        self.assertNotIn("battery-b",format_charge_trace_history(
            "battery-a",all_a))
        self.assertIn("14.70",format_charge_trace_history(
            "battery-a",all_a))
        self.assertIn("НЕ текущее состояние",format_charge_trace_history(
            "battery-a",all_a))
        self.assertIn("не подтверждают завершение MAIN/FINISH",
            format_charge_trace_history("battery-a",all_a))
        self.assertEqual(await latest_trace_sessions_for_battery(
            "battery-a' OR 1=1 --",db=self.db),[])
        with self.assertRaisesRegex(ValueError,"cross_battery"):
            format_charge_trace_history("battery-b",all_a)


if __name__=="__main__":
    unittest.main()
