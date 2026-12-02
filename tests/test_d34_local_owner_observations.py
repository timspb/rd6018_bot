"""D34 analytics consumes the canonical actual RD and D18 owner contracts."""
import time
import unittest

from application.research_program_observation import (
    rd_native_observation, bw_discharge_observation, operator_sg_observation,
)
from runtime.charge.analytics.research_conditions import evaluate_condition
from battery_diagnostics import SpecificGravityMeasurement
from runtime.discharge.offline_monitor import observe_discharge
from tests.test_d18_discharge_offline import begin, sample, program


class LocalResearchObservations(unittest.TestCase):
    def test_native_callback_quality_and_trend_without_d33(self):
        now=time.monotonic()
        values={"battery_voltage":12.6,"current":.8,"temp_ext":25.}
        native={"_meta":{},**values}
        for index,name in enumerate(values,1):
            native["_meta"][name]={
                "status":"ok","source":"esp_native_api","source_key":name,
                "native_type":"SensorState","subscription_timestamp_monotonic":now,
                "connection_generation":2,"device_id":0,"key":index,
            }
        observed=rd_native_observation(native,now_monotonic=now)
        self.assertEqual(observed["values"]["voltage_v"],12.6)
        self.assertEqual(observed["source"],"native_rd")
        condition={"field":"voltage_v","source":"native_rd",
                   "op":"gte","value":12.5,"max_gap_s":5}
        self.assertTrue(evaluate_condition(
            condition,samples=[observed],now_s=now,stage_results={}).matched)
        native["_meta"]["current"]["source"]="ha_cache"
        self.assertIsNone(rd_native_observation(native,now_monotonic=now))
        self.assertIsNone(evaluate_condition(
            condition,samples=[],now_s=now,stage_results={}).matched)

    def test_bw_only_from_actual_d18_reducer_and_no_false_full(self):
        attempt=begin(program())
        tick=observe_discharge(attempt,sample(0,12.6,3))
        self.assertTrue(tick.attempt.qualified_coverage)
        observed=bw_discharge_observation(tick)
        self.assertEqual(observed["values"]["discharge_ah"],0.)
        tick2=observe_discharge(tick.attempt,sample(10,12.,3))
        measured=bw_discharge_observation(tick2)
        self.assertAlmostEqual(measured["values"]["discharge_ah"],3.*10/3600)
        self.assertTrue(evaluate_condition(
            {"field":"discharge_ah","source":"bw600","op":"gte",
             "value":.005,"max_gap_s":2},
            samples=[measured],now_s=10,stage_results={}).matched)
        bogus=observe_discharge(tick2.attempt,
                                sample(20,11.8,20.))  # beyond reviewed I bound
        self.assertIsNone(bw_discharge_observation(bogus))

    def test_manual_sg_original_battery_record_and_age(self):
        obs=SpecificGravityMeasurement.from_iterable(
            battery_id="battery:one",measured_at=100.,
            cells=(1.26,1.27,None,None,None,None),temperature_c=25.)
        recorded=operator_sg_observation(obs,battery_id="battery:one",
                 now_wall_s=110.,now_monotonic=1000.,max_age_s=20.)
        self.assertEqual(recorded["timestamp_s"],990.)
        self.assertTrue(evaluate_condition(
            {"field":"sg_cell_1","source":"operator","op":"gte",
             "value":1.25,"max_gap_s":20},
            samples=[recorded],now_s=1000.,stage_results={}).matched)
        self.assertIsNone(operator_sg_observation(
            obs,battery_id="battery:two",now_wall_s=110.,
            now_monotonic=1000.,max_age_s=20.))
        self.assertIsNone(operator_sg_observation(
            obs,battery_id="battery:one",now_wall_s=200.,
            now_monotonic=1000.,max_age_s=20.))


if __name__=="__main__":
    unittest.main()
