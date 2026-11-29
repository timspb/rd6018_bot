"""D08 REQ-03/07: actual Native provenance and continuous free-CV evidence."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from runtime.charge.evidence.first_stage import qualify_main_native
from signal_analyzer import SignalAnalyzer, SignalSample, SignalEvent
from recovery_session import RecoveryTracePoint
from recovery_shadow import ShadowRecoveryRuntime
from pb_domain import ChargeIntent


def live(t, *, current=.2, iset=1.2, mode=0, output=1, generation=5):
    values = {"battery_voltage":14.7, "current":current, "temp_ext":25.,
              "regulation_code":mode, "output_state_code_v2":output,
              "set_voltage_readback_v2":14.7, "set_current_readback_v2":iset}
    aliases = {"set_voltage_readback_v2":"configured_voltage",
               "set_current_readback_v2":"configured_current"}
    values["_meta"] = {key: {"source":"esp_native_api","source_key":aliases.get(key,key),
        "native_type":"SensorState","status":"ok","connection_generation":generation,
        "key":n,"device_id":0,"subscription_timestamp_monotonic":t,
        "last_reported":"synthetic"} for n,key in enumerate(values,1)}
    return values


def qualify(values, previous=None, *, now=None, segment=("session",1,2,0), transition=False):
    return qualify_main_native(values, previous=previous, segment=segment,
        now_monotonic=values["_meta"]["current"]["subscription_timestamp_monotonic"]+1 if now is None else now,
        target_v=14.7, voltage=values["battery_voltage"],current=values["current"],
        temperature=values["temp_ext"],is_cv=True,is_cc=False,transition=transition)


class MainNativeTests(unittest.TestCase):
    def test_free_cv_requires_new_callbacks_and_same_segment(self):
        c,r=qualify(live(100)); self.assertEqual(r["reason"],"new_measurement_segment")
        c,r=qualify(live(130),c); self.assertTrue(r["eligible"])
        self.assertEqual(r["consumed_callback_interval_s"],30)
        self.assertEqual(r["fields"]["current"]["subscription_monotonic"],130)
        _,r=qualify(live(130),c); self.assertEqual(r["reason"],"native_sample_replayed")
        _,r=qualify(live(160,generation=6),c); self.assertEqual(r["reason"],"new_measurement_segment")
        _,r=qualify(live(160),c,segment=("new",1,2,0)); self.assertFalse(r["eligible"])
        _,r=qualify(live(300),c); self.assertEqual(r["reason"],"native_sample_gap")

    def test_cc_clip_transition_stale_mixed_alias(self):
        c,_=qualify(live(100))
        for values,reason in [
            (live(130,mode=1),"not_proven_native_cv_on"),
            (live(130,current=1.18),"current_at_limit_or_unknown"),
            (live(130,output=0),"not_proven_native_cv_on"),
            (live(130,iset=1.4),"new_measurement_segment")]:
            with self.subTest(reason=reason):
                _,r=qualify(values,c); self.assertEqual(r["reason"],reason)
        _,r=qualify(live(130),c,transition=True); self.assertEqual(r["reason"],"setpoint_or_output_transition")
        _,r=qualify(live(130),c,now=155); self.assertFalse(r["eligible"])
        bad=live(130); bad["_meta"]["current"]["connection_generation"]=6
        _,r=qualify(bad,c); self.assertEqual(r["reason"],"mixed_native_epoch")
        bad=live(130); bad["_meta"]["current"]["source"]="ha_rest"
        _,r=qualify(bad,c); self.assertFalse(r["eligible"])
        bad=live(130); bad["_meta"]["current"]["key"]=bad["_meta"]["battery_voltage"]["key"]
        _,r=qualify(bad,c); self.assertFalse(r["eligible"])
        bad=live(130); bad["_meta"]["current"]["source_key"]="configured_current"
        _,r=qualify(bad,c); self.assertFalse(r["eligible"])

    def test_analyzer_rejects_fake_plateau_and_restarts_hold(self):
        a=SignalAnalyzer(); a.reset_stage("Main Charge",target_voltage_v=14.7)
        def sample(t, eligible=True, current=.2):
            return a.observe(SignalSample(t,14.7,current,25.,True,False,eligible))
        for t in range(0,900,30):
            self.assertNotIn(SignalEvent.CURRENT_PLATEAU,sample(t).events)
        self.assertIn(SignalEvent.CURRENT_PLATEAU,sample(900).events)
        bad=sample(930,False,.01)
        self.assertIsNone(bad.metrics.current_min_a)
        self.assertEqual(bad.metrics.main_stable_hold_s,0)
        self.assertNotIn(SignalEvent.CURRENT_PLATEAU,bad.events)
        self.assertEqual(sample(960).metrics.main_stable_hold_s,0)
        self.assertEqual(sample(990).metrics.main_stable_hold_s,30)
        self.assertNotIn(SignalEvent.CURRENT_PLATEAU,sample(1200).events)

    def test_full_qualified_hold_uses_only_new_window(self):
        a=SignalAnalyzer(); a.reset_stage("Main Charge", target_voltage_v=14.7)
        a.observe(SignalSample(0,14.7,.01,25.,True,False,False))
        for t in range(30,10831,30):
            m=a.observe(SignalSample(t,14.7,.2,25.,True,False,True)).metrics
        self.assertEqual(m.current_min_a,.2)
        self.assertEqual(m.main_stable_hold_s,10800)
        a.observe(SignalSample(10860,14.7,.2,25.,True,False,False))
        self.assertEqual(a.observe(SignalSample(10890,14.7,.2,25.,True,False,True)).metrics.main_stable_hold_s,0)

    def test_off_breaks_window_even_with_zero_current(self):
        r=ShadowRecoveryRuntime(battery_id="test",started_at=1,intent=ChargeIntent.NORMAL)
        def point(t,eligible,i):
            return RecoveryTracePoint(t,"Main Charge",14.7,i,25.,True,14.7,0.,False,eligible)
        r.observe(point(100,True,.2),output_is_on=True)
        self.assertEqual(r.observe(point(130,True,.2),output_is_on=True).analysis.metrics.main_stable_hold_s,30)
        r.observe(point(160,False,0),output_is_on=False)
        self.assertEqual(r.observe(point(190,True,.2),output_is_on=True).analysis.metrics.main_stable_hold_s,0)


class MainNativeIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_application_tick_blocks_unqualified_tail_and_persists_reason(self):
        from charge_controller import ManagedChargeController
        from application.charge_session_tick import run_charge_session_tick
        from tests.test_charge_controller_authority import FixedRuntime, analysis_at
        host=ManagedChargeController(object())
        host.current_stage=host.STAGE_MAIN
        host.battery_type="Ca/Ca"; host.ah_capacity=72
        host._v2_intent=ChargeIntent.NORMAL
        host._v2_target_voltage_v=14.7
        host.stage_start_time=1000; host.total_start_time=1000
        host._last_known_output_on=True
        host._v2_runtime=FixedRuntime(analysis_at(14000,voltage=14.7,current=.2,
                          current_min=.2,seconds_since_min=4*3600))
        # Invalid provenance must defeat even a previously ready analysis.
        with patch("application.charge_session_tick.time.time",return_value=14000), patch(
                "application.charge_session_tick.time.monotonic",return_value=131):
            actions=await run_charge_session_tick(host,14.7,.2,25.,True,1.,True,
                                                 is_cc=False,native_live=live(130,iset=.2))
        self.assertEqual(host.current_stage,host.STAGE_MAIN)
        self.assertNotIn("turn_off",actions)
        self.assertEqual(actions["recovery_shadow"]["trace_point"]["main_native"]["reason"],
                         "current_at_limit_or_unknown")
        self.assertFalse(actions["recovery_shadow"]["trace_point"]["main_cv_eligible"])
        conclusion=host._analytical_conclusion
        self.assertTrue(conclusion.native_fresh)
        self.assertIsNone(conclusion.comparable_window)
        self.assertEqual(conclusion.functional.function.value,"UNKNOWN")
        self.assertEqual(conclusion.functional.effect.value,"UNKNOWN")
        self.assertEqual(actions["recovery_shadow"]["trace_point"]["analytical_conclusion"]["useful_effect"],"UNKNOWN")
