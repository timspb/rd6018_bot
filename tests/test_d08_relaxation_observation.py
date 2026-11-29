"""Synthetic observation provenance, no claim of physical OFF isolation."""
import unittest
from types import SimpleNamespace
from dataclasses import replace
from runtime.charge.evidence.relaxation import observe_relaxation
from runtime.charge.evidence.analytical_conclusion import project_observation, conclusion_metadata
from application.relaxation_observation import attach_rest_observation, invalidate_rest_observation
from recovery_session import RecoveryTracePoint
from tests.test_d08_shared_observation import snapshot


def rest(t,v=13.5,**kwargs):
    live=snapshot(t,output=0,current=0.,**kwargs)
    live["battery_voltage"]=v
    return live


class RelaxationTests(unittest.TestCase):
    def setUp(self):
        self.cursor=None
    def observe(self,t,live=None,**kwargs):
        self.cursor,r=observe_relaxation(self.cursor, rest(t) if live is None else live,
                 identity=kwargs.pop("identity",("session","battery","rest")),
                 now_monotonic=t+1.,**kwargs)
        return r
    def test_observed_drop_uses_native_voltage_clock_not_stage_start(self):
        a=self.observe(100,rest(100,13.5))
        b=self.observe(130,rest(130,13.4))
        self.assertEqual(a.sample_count,1)
        self.assertEqual(b.sample_count,2)
        self.assertEqual(b.observed_span_s,30.)
        self.assertAlmostEqual(b.voltage_drop_v,.1)
        self.assertFalse(b.continuous_off_proven)
        self.assertFalse(b.isolated_rest_proven)
        self.assertFalse(b.terminal_voltage_qualified)
    def test_invalid_replayed_off_on_and_gap_break(self):
        for kind in ("replay","unknown","on","missing","stale","nonzero","mixed","transition","barrier"):
            with self.subTest(kind=kind):
                self.cursor=None
                self.observe(100)
                live=rest(130)
                opts={}
                if kind=="replay":live=rest(100)
                if kind=="unknown":live["switch"]="unknown"
                if kind=="on":live=snapshot(130)
                if kind=="missing":live.pop("battery_voltage")
                if kind=="stale":live["_meta"]["temp_ext"]["subscription_timestamp_monotonic"]=90.
                if kind=="nonzero":live["current"]=.01
                if kind=="mixed":live["_meta"]["temp_ext"]["connection_generation"]=6
                if kind=="transition":opts["interrupted"]=True
                if kind=="barrier":opts["after_monotonic"]=135.
                self.assertEqual(self.observe(130,live,**opts).sample_count,0)
                self.assertEqual(self.observe(160).sample_count,1)
        self.assertEqual(self.observe(500).sample_count,1)
        self.assertEqual(self.observe(530,rest(530,generation=6)).sample_count,1)
        self.assertEqual(self.observe(560,rest(560,generation=6),identity=("new","battery","rest")).sample_count,1)
    def test_projection_never_changes_function_or_diagnostic_authority(self):
        host=SimpleNamespace()
        c=project_observation(RecoveryTracePoint(1000.,"Safe Wait",13.5,0.,25.),
                              session_id="session",battery_id="battery",output_on=False)
        host._analytical_conclusion=c
        attach_rest_observation(host,rest(100),now_monotonic=101.,eligible=True)
        host._analytical_conclusion=c
        attach_rest_observation(host,rest(130,13.4),now_monotonic=131.,eligible=True)
        report=host._analytical_conclusion
        self.assertEqual(report.functional,c.functional)
        self.assertIs(report.diagnostics,c.diagnostics)
        self.assertIsNone(report.comparable_window)
        self.assertEqual(conclusion_metadata(report)["relaxation"]["sample_count"],2)
        invalidate_rest_observation(host)
        host._analytical_conclusion=c
        attach_rest_observation(host,rest(160),now_monotonic=161.,eligible=True)
        self.assertEqual(host._analytical_conclusion.relaxation.sample_count,1)
