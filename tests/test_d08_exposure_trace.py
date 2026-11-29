"""Measured DESULF intervals: synthetic Native callbacks, never live I/O."""
import unittest
from unittest.mock import patch
from runtime.telemetry.accumulator import recovery_exposure_sample, summarize_recovery_exposure
from tests.test_d08_main_native_evidence import live
from application.charge_session_tick import run_charge_session_tick


def sample(t, *, i=1., p=14., output=1, generation=5, segment=("s",1.,1,2.), interrupted=False):
    report=live(t,current=i,output=output,generation=generation)
    report["power"]=p
    report["switch"]="on" if output else "off"
    report["_meta"]["power"]={**report["_meta"]["current"],"key":100,"source_key":"power"}
    return recovery_exposure_sample(report,segment=segment,now_monotonic=t+1,interrupted=interrupted)


class ExposureTests(unittest.TestCase):
    def test_trapezoid_actual_current_and_power_not_setpoints(self):
        result=summarize_recovery_exposure([sample(100,i=1.,p=14.),sample(130,i=2.,p=28.)],max_gap_s=120)
        self.assertEqual(result["observed_on_interval_s"],30)
        self.assertAlmostEqual(result["estimated_ah"],45/3600)
        self.assertAlmostEqual(result["estimated_wh"],630/3600)
        self.assertFalse(result["budget_eligible"])
        self.assertIsNone(sample(100)["native_ah"])
        self.assertIsNone(sample(100)["native_wh"])

    def test_no_credit_through_interruption_replay_gap_or_reconnect(self):
        for nxt in (sample(100),sample(250),sample(130,generation=6),
                    sample(130,segment=("s",1.,2,3.)),sample(130,interrupted=True),
                    sample(130,output=0),None,{"valid":False}):
            with self.subTest(nxt=nxt):
                result=summarize_recovery_exposure([sample(100),nxt],max_gap_s=120)
                self.assertEqual(result["estimated_ah"],0)
                self.assertEqual(result["estimated_wh"],0)
                self.assertEqual(result["accepted_intervals"],0)
        result=summarize_recovery_exposure([sample(100,output=0),sample(130,output=0)],max_gap_s=120)
        self.assertEqual(result["observed_off_intervals"],1)

    def test_missing_and_conflicting_source_are_not_zero(self):
        report=live(100)
        report["switch"]="on"
        result=recovery_exposure_sample(report,segment=("s",1.,1,2.),now_monotonic=101)
        self.assertFalse(result["valid"])
        self.assertIsNone(result["fields"]["power"]["value"])
        report["power"]=14.
        report["_meta"]["power"]={**report["_meta"]["current"],"key":100,"source_key":"power"}
        report["switch"]="off"
        self.assertFalse(recovery_exposure_sample(report,segment=("s",1.,1,2.),now_monotonic=101)["valid"])
        report["switch"]="on"
        self.assertFalse(recovery_exposure_sample(report,segment=("s",1.,1,2.),now_monotonic=150)["valid"])


class ExposureTickTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_tick_captures_native_exposure_without_new_commands(self):
        from charge_controller import ManagedChargeController
        from pb_domain import ChargeIntent
        host=ManagedChargeController(object())
        host.battery_type="EFB";host.ah_capacity=72
        host._v2_intent=ChargeIntent.RECOVERY
        host.current_stage=host.STAGE_DESULFATION
        host.stage_start_time=1000.;host.total_start_time=1000.
        host._v2_target_voltage_v=16.3
        host._last_known_output_on=True
        report=live(100,current=1.)
        report["power"]=14.
        report["switch"]="on"
        report["_meta"]["power"]={**report["_meta"]["current"],"key":100,"source_key":"power"}
        with patch("application.charge_session_tick.time.time",return_value=1030.),patch(
                "application.charge_session_tick.time.monotonic",return_value=101.):
            actions=await run_charge_session_tick(host,14.7,1.,25.,True,0.,True,is_cc=False,native_live=report)
        exposure=actions["recovery_shadow"]["trace_point"]["recovery_exposure"]
        self.assertTrue(exposure["valid"])
        self.assertEqual(exposure["fields"]["power"]["value"],14.)
        self.assertNotIn("turn_on",actions)
        self.assertNotIn("set_voltage",actions)
