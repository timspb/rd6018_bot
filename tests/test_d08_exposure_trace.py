"""Measured DESULF intervals: synthetic Native callbacks, never live I/O."""
import unittest
from unittest.mock import patch
from runtime.telemetry.accumulator import recovery_exposure_sample, summarize_recovery_exposure
from tests.test_d08_main_native_evidence import live
from application.charge_session_tick import run_charge_session_tick


def add_exposure_fields(report,power=14.):
    for key,value,identity in (("power",power,100),("voltage",14.,101),("protection_code",0,102)):
        report[key]=value
        report["_meta"][key]={**report["_meta"]["current"],"key":identity,"source_key":key}


def sample(t, *, i=1., p=14., output=1, generation=5, segment=("s",1.,1,2.), interrupted=False):
    report=live(t,current=i,output=output,generation=generation)
    add_exposure_fields(report,p)
    report["switch"]="on" if output else "off"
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

    def test_restart_setpoint_and_after_action_boundaries(self):
        from copy import deepcopy
        first=sample(100)
        for field in ("set_voltage_readback_v2","set_current_readback_v2"):
            second=sample(130)
            second["fields"][field]["value"] += .1
            self.assertEqual(summarize_recovery_exposure([first,second],max_gap_s=120)["accepted_intervals"],0)
        restarted=sample(130)
        restarted["process_epoch"]="synthetic-restarted-process"
        later=sample(160)
        later["process_epoch"]=restarted["process_epoch"]
        result=summarize_recovery_exposure([first,restarted,later],max_gap_s=120)
        self.assertEqual(result["observed_on_interval_s"],30)
        self.assertEqual(result["consumed_cadence"]["count"],1)
        self.assertEqual(result["consumed_current_callback_cadence"]["mean_s"],30)
        changed=sample(130,interrupted=True)
        self.assertEqual(summarize_recovery_exposure([first,changed,sample(160)],max_gap_s=120)["accepted_intervals"],0)
        legacy=deepcopy(first);legacy.pop("schema_version")
        result=summarize_recovery_exposure([legacy,sample(130)],max_gap_s=120)
        self.assertEqual(result["legacy_unqualified_samples"],1)
        self.assertEqual(result["accepted_intervals"],0)
        self.assertFalse(result["budget_eligible"])

    def test_no_double_credit_after_out_of_order_or_malformed_sample(self):
        seq=[sample(100),sample(130),sample(100),sample(130),sample(160)]
        self.assertEqual(summarize_recovery_exposure(seq,max_gap_s=120)["accepted_intervals"],1)
        broken=sample(130);broken["fields"]["current"]["stamp"]=None
        self.assertEqual(summarize_recovery_exposure([sample(100),broken,sample(160)],max_gap_s=120)["accepted_intervals"],0)

    def test_missing_and_conflicting_source_are_not_zero(self):
        report=live(100)
        report["switch"]="on"
        result=recovery_exposure_sample(report,segment=("s",1.,1,2.),now_monotonic=101)
        self.assertFalse(result["valid"])
        self.assertIsNone(result["fields"]["power"]["value"])
        add_exposure_fields(report)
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
        add_exposure_fields(report)
        report["switch"]="on"
        with patch("application.charge_session_tick.time.time",return_value=1030.),patch(
                "application.charge_session_tick.time.monotonic",return_value=101.):
            actions=await run_charge_session_tick(host,14.7,1.,25.,True,0.,True,is_cc=False,native_live=report)
        exposure=actions["recovery_shadow"]["trace_point"]["recovery_exposure"]
        self.assertTrue(exposure["valid"])
        self.assertEqual(exposure["fields"]["power"]["value"],14.)
        self.assertNotIn("turn_on",actions)
        self.assertNotIn("set_voltage",actions)
