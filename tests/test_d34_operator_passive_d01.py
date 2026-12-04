"""D34.35 virtual source-only D01: original Native and real SQLite registry.

No production ESP, RD6018, physical CASE-002 or WB600 actuation.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase

import database
from battery_registry import init_battery_registry,upsert_battery
from battery_diagnostics_store import init_battery_diagnostics_store
from battery_diagnostics_d01_store import latest_passive_rd_d01
from pb_domain import BatteryIdentity,BatteryChemistry,ChargeIntent
from rd6018_telemetry import DEFAULT_CRITICAL_MAX_AGE_S
from application.passive_rd_d01 import observe_operator_passive_d01
from runtime.ui.telegram.passive_rd_d01_report import format_passive_rd_d01
from runtime.ui.telegram.start_recipe_selection_buttons import (
    _recipe_preview_keyboard,install_start_recipe_selection_routes)
from tests.test_b863_recipe_selection_ingress import _Router


def native_rd(*,stamp:float,gen=2,voltage=12.60,current=.0,
              temperature=24.,output_on=0):
    values={
        "battery_voltage":voltage,"current":current,
        "temp_ext":temperature,"output_state_code_v2":output_on}
    meta={}
    for i,name in enumerate(values,1):
        meta[name]={
            "source":"esp_native_api","source_key":name,
            "native_type":"SensorState","status":"ok",
            "subscription_timestamp_monotonic":stamp,
            "connection_generation":gen,"device_id":0,"key":i}
    return {**values,"_meta":meta}


class OriginalReadSource:
    def __init__(self,live):
        self.live=live
        self.read_count=0
        self.commands=[]

    async def get_all_live(self):
        self.read_count+=1
        return self.live

    async def read_live(self):
        return await self.get_all_live()


class PassiveRDOneClick(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.old_path=database.DB_PATH
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        database.DB_PATH=str(Path(self.temp.name)/"d01.db")
        await init_battery_registry()
        await init_battery_diagnostics_store()
        self.id=BatteryIdentity(
            "virtual-efb",BatteryChemistry.EFB,70.,"Virtual Maker","V-EFB")
        await upsert_battery(self.id,updated_at=100.)
        self.source=OriginalReadSource(native_rd(stamp=100.))
        self.app=SimpleNamespace(hass=self.source)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.old_path

    async def take(self,*,stamp,wall,**kwargs):
        self.source.live=native_rd(stamp=stamp,**kwargs)
        return await observe_operator_passive_d01(
            self.app,"virtual-efb",
            now_monotonic=stamp+.1,measured_at_s=wall)

    async def test_real_native_two_on_demand_reads_persist_and_compare(self):
        first=await self.take(stamp=100.,wall=100000.)
        self.assertEqual(first.status,"MEASURED_RD_OUTPUT_OFF")
        self.assertEqual(first.source_record_id,1)
        self.assertEqual(first.comparison.status,"BASELINE_ONLY")
        second=await self.take(
            stamp=3700.,wall=103600.,voltage=12.55,temperature=25.2)
        self.assertEqual(second.comparison.status,
                         "MEASURED_RD_OFF_DELTA_ONLY")
        self.assertAlmostEqual(second.comparison.delta_v,-.05)
        self.assertAlmostEqual(second.comparison.delta_temp_c,1.2)
        self.assertEqual(second.comparison.elapsed_s,3600.)
        self.assertEqual(await latest_passive_rd_d01("virtual-efb"),
                         second.sample)
        self.assertEqual(self.source.read_count,2)
        self.assertEqual(self.source.commands,[])
        report=format_passive_rd_d01(second)
        self.assertIn("ΔU -0.050 В",report)
        self.assertIn("ΔT +1.2 °C",report)
        self.assertIn("1.00 ч",report)
        self.assertIn("не оценка SOC",report)

    async def test_native_r18_ON_never_persists_as_passive(self):
        result=await self.take(stamp=100.,wall=100000.,output_on=1)
        self.assertIsNone(result.sample)
        self.assertIsNone(await latest_passive_rd_d01("virtual-efb"))
        self.assertIn("Запись не создана",format_passive_rd_d01(result))

    async def test_ha_cache_stale_or_foreign_epoch_never_persists(self):
        for mutation in ("cache","stale","generation"):
            live=native_rd(stamp=100.)
            meta=live["_meta"]["output_state_code_v2"]
            if mutation=="cache":
                meta["source"]="ha_cache"
            elif mutation=="stale":
                # Preserve the canonical (user-expanded) Native freshness
                # window; stale means older than that source policy, not an
                # invented fixed 10-second limit.
                meta["subscription_timestamp_monotonic"]=(
                    100.-float(DEFAULT_CRITICAL_MAX_AGE_S)-1.)
            else:
                meta["connection_generation"]=3
            self.source.live=live
            result=await observe_operator_passive_d01(
                self.app,"virtual-efb",now_monotonic=100.,
                measured_at_s=100000.)
            self.assertIsNone(result.sample,mutation)
        self.assertIsNone(await latest_passive_rd_d01("virtual-efb"))

    async def test_reregister_battery_keeps_old_baseline_but_not_its_trend(self):
        first=await self.take(stamp=100.,wall=100000.)
        new=BatteryIdentity(
            "virtual-efb",BatteryChemistry.EFB,70.,"Other","Different")
        await upsert_battery(new,updated_at=500.,replace_instance=True)
        second=await self.take(stamp=200.,wall=101000.,voltage=12.48)
        # A replacement has no attributable predecessor in the current
        # physical-instance query. Its first D01 is a new baseline, not a
        # comparison against archived observations of the old battery.
        self.assertEqual(second.comparison.status,"BASELINE_ONLY")
        self.assertIsNone(second.comparison.delta_v)
        self.assertNotEqual(first.sample.registry_snapshot,
                            second.sample.registry_snapshot)

    async def test_backwards_clock_keeps_record_without_false_trend(self):
        await self.take(stamp=100.,wall=100000.)
        result=await self.take(stamp=200.,wall=99999.,voltage=12.4)
        self.assertEqual(result.comparison.status,"OPERATOR_WALL_CLOCK_REVERSED")
        self.assertIsNone(result.comparison.delta_v)

    async def test_unregistered_battery_does_not_read_rd(self):
        result=await observe_operator_passive_d01(
            self.app,"unknown",now_monotonic=100.,measured_at_s=100000.)
        self.assertEqual(result.status,"BATTERY_NOT_REGISTERED")
        self.assertEqual(self.source.read_count,0)

    async def test_telegram_d01_click_never_changes_existing_pending_start(self):
        self.app.router=_Router()
        async def allowed(call):
            return True
        self.app._check_chat_and_respond=allowed
        self.app._user_recipe_catalog=SimpleNamespace(
            active_recipes=lambda:(),
            library=SimpleNamespace(root=Path(self.temp.name)/"recipes"))
        pending=SimpleNamespace(
            battery_id="virtual-efb",intent=ChargeIntent.NORMAL,
            research_program_id="existing-program",
            research_program_version=7)
        state={7:pending}
        sent=[]
        async def ack(call,*args,**kwargs):
            sent.append(("ack",args,kwargs))
        async def answer(call,text,**kwargs):
            sent.append(("answer",text,kwargs))
        keyboard=_recipe_preview_keyboard(
            self.app,"v2_battery_start",battery_id="virtual-efb")
        callbacks=[b.callback_data for row in keyboard.inline_keyboard
                   for b in row]
        self.assertEqual(sum(
            value.startswith("v2_d01_begin:") for value in callbacks),1)
        install_start_recipe_selection_routes(
            self.app,pending_start=state,acknowledge=ack,
            answer=answer,preview_keyboard=lambda cb:cb)
        call=SimpleNamespace(
            data=next(x for x in callbacks if x.startswith("v2_d01_begin:")),
            from_user=SimpleNamespace(id=7))
        import time
        self.source.live=native_rd(stamp=time.monotonic())
        await self.app.router.handlers["pick_research_program_handler"](call)
        self.assertIs(state[7],pending)
        self.assertEqual(sent[-1][0],"answer")
        self.assertIn("D01 · пассивная диагностика",sent[-1][1])
        self.assertTrue(any(
            button.callback_data.startswith("v2_d01_repeat:")
            for row in sent[-1][2]["reply_markup"].inline_keyboard
            for button in row))
        self.assertEqual(self.source.read_count,1)
        self.assertEqual(self.source.commands,[])


if __name__=="__main__":
    import unittest
    unittest.main()
