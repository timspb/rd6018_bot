"""D34 one canonical START -> actual battery SG store -> D18 manual visit.

No fabricated stage-completion object, independent command, new measurement
store or physical Output. A stale record must not satisfy this visit.
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest import IsolatedAsyncioTestCase

import database
from battery_registry import init_battery_registry,upsert_battery
from battery_diagnostics_store import (
    init_battery_diagnostics_store,record_specific_gravity,
)
from battery_diagnostics import SpecificGravityMeasurement
from pb_domain import BatteryIdentity,BatteryChemistry
from application.start_transaction_service import start_profile_transactional_result
from application.research_session_readback import inspect_existing_research_session
from tests.test_start_transaction_service import FakeMessage
from tests import test_d34_single_start_virtual_owner as _base


def sg_program(version: int):
    return {
        "id":"nir_manual_sg","version":version,"battery_id":"efb-70",
        "purpose":"research","limits":{"max_total_s":180,"max_transitions":8},
        "stages":[
            {"id":"diagnose","operation":"diagnostics",
             "limits":{"max_s":20}},
            {"id":"manual_cell_2","operation":"manual",
             "observation_field":"sg_cell_2",
             "limits":{"max_s":45}},
            {"id":"evaluate","operation":"analysis","limits":{"max_s":20}},
            {"id":"disposition","operation":"disposition",
             "limits":{"max_s":20}},
        ],
    }


class OriginalManualSgStage(IsolatedAsyncioTestCase):
    tick=_base.OriginalStartCompositionAcceptance.tick

    async def asyncSetUp(self):
        await _base.OriginalStartCompositionAcceptance.asyncSetUp(self)
        await database.close_db()
        self.original_db_path=database.DB_PATH
        database.DB_PATH=str(Path(self.root.name)/"battery_diagnostics.sqlite")
        await init_battery_registry()
        await upsert_battery(BatteryIdentity(
            "efb-70",BatteryChemistry.EFB,70.,"Virtual","SG"),updated_at=100.)
        await init_battery_diagnostics_store()
        self.research.save(sg_program(1))
        self.pending.research_program_id="nir_manual_sg"
        self.pending.research_program_version=1

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.original_db_path

    async def test_only_new_same_battery_cell_measurement_advances_one_start(self):
        # Prior hydrometer reading has chemistry context, but is NOT this
        # exact stage's manual measurement.
        await record_specific_gravity(SpecificGravityMeasurement.from_iterable(
            battery_id="efb-70",measured_at=900.,temperature_c=24.2,
            cells=(1.24,1.245,1.25,1.26,1.25,1.255)))
        message=FakeMessage()
        admitted=await start_profile_transactional_result(
            self.app,message,self.pending)
        self.assertTrue(admitted.started,(admitted,message.answers))
        self.assertEqual(self.app.execution_port.physical,[])
        host=self.app.charge_controller
        host._research_started_monotonic=100.
        host._research_stage_started_monotonic=100.
        first=await self.tick(100.,output=False)
        self.assertIn("manual_cell_2",first["log_event"])
        waiting=await self.tick(105.,output=False)
        self.assertEqual(waiting["log_event"],
                         "RESEARCH_MANUAL_MEASUREMENT_PENDING")
        self.assertEqual(len(host._research_sequence_cursor.completed),1)

        # The existing battery-specific SQLite record provides the actual
        # cell, timestamp, and sample temperature; no synthetic D18 outcome.
        await record_specific_gravity(SpecificGravityMeasurement.from_iterable(
            battery_id="efb-70",measured_at=1107.,temperature_c=26.4,
            cells=(1.245,1.255,1.26,1.25,1.25,1.255),
            context="virtual stage manual",source="manual"))
        advanced=await self.tick(110.,output=False)
        self.assertIn("evaluate",advanced.get("log_event",""))
        self.assertEqual(len(host._research_sequence_cursor.completed),2)
        assert host._research_sequence_cursor.completed[-1]=="manual_cell_2"
        await self.tick(115.,output=False)
        finished=await self.tick(120.,output=False)
        self.assertIn("RESEARCH_PROGRAM_FINISHED",finished.get("log_event",""))
        self.assertEqual(self.app.execution_port.physical,[])

        result=inspect_existing_research_session(
            path=self.session_file,kind="composite",
            session_id=host._research_session_id,
            program=self.research.load("nir_manual_sg",1))
        self.assertEqual(result["status"],"RECIPE_SEQUENCE_FINISHED")
        manual=next(x for x in result["events"]
                    if x["stage"]=="manual_cell_2")
        observation=manual["observed"]["last_qualified_measurement"]
        self.assertEqual(observation["battery_id"],"efb-70")
        self.assertEqual(observation["values"]["sg_cell_2"],1.255)
        self.assertEqual(observation["sample_temperature_c"],26.4)
        self.assertEqual(observation["measured_at_wall_s"],1107.)
        self.assertEqual(observation["visit"],1)
        self.assertEqual(result["observed_program_dose"]["observed_charge_ah"],0.)
        self.assertEqual(result["observed_program_dose"]["observed_discharge_ah"],0.)
        self.assertFalse(result["physical_output_off_confirmed_now"])


if __name__=="__main__":
    import unittest
    unittest.main()
