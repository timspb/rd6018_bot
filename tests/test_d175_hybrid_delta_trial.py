import unittest
from runtime.replay.hybrid_delta_trial import HybridDeltaTrial, HybridDeltaTrialRecipe, TrialMode


def drive(mode, fn, duration=2700, step=30, recipe=None):
    d=HybridDeltaTrial(recipe)
    out=[]
    for t in range(0,duration+1,step):
        v,i=fn(t)
        out.append(d.observe(float(t),mode,v,i,26.0))
    return d,out


class D175Trial(unittest.TestCase):
    def test_cc_gradual_fall_reaches_shadow_candidate(self):
        # A persistent 0.18 V fall over 45 minutes, fixed current.
        d,events=drive("cc",lambda t:(16.65-0.18*t/2700,3.06))
        self.assertEqual(events[-1].status,"candidate")
        self.assertFalse(events[-1].eligible_to_stop)
        self.assertGreater(events[-1].delta,0.1)

    def test_cv_current_rise_reaches_shadow_candidate(self):
        # CV current rises from 1.0 A to 1.7 A over 45 minutes.
        d,events=drive("cv",lambda t:(14.7,1+0.7*t/2700))
        self.assertEqual(events[-1].status,"candidate")
        self.assertFalse(events[-1].eligible_to_stop)

    def test_cc_noise_and_brief_sag_does_not_trigger(self):
        # 40 mV periodic noise and a temporary sag that recovers.
        def values(t):
            sag=0.06 if 600<=t<840 else 0
            return 16.62-(t%90==0)*0.01-sag,3.06
        d,events=drive("cc",values)
        self.assertNotIn("candidate",[x.status for x in events])

    def test_cv_short_spike_does_not_trigger(self):
        def values(t):
            spike=0.4 if 750<=t<900 else 0
            return 14.7,1+spike
        _,events=drive("cv",values)
        self.assertNotIn("candidate",[x.status for x in events])

    def test_mode_change_resets_history(self):
        d=HybridDeltaTrial()
        for t in range(0,1300,30):
            d.observe(t,"cc",16.6-0.08*t/1300,3.06)
        n=d.reset_count
        e=d.observe(1320,"cv",14.7,1.0)
        self.assertEqual(e.status,"warming")
        self.assertEqual(d.reset_count,n+1)

    def test_telemetry_gap_resets(self):
        d=HybridDeltaTrial()
        for t in range(0,600,30):
            d.observe(t,"cc",16.6,3.0)
        n=d.reset_count
        e=d.observe(1200,"cc",16.4,3.0)
        self.assertEqual(e.status,"warming")
        self.assertEqual(d.reset_count,n+1)

    def test_stale_timestamp_rejected(self):
        d=HybridDeltaTrial()
        d.observe(100,"cc",16.5,3.0)
        with self.assertRaisesRegex(ValueError,"non-increasing"):
            d.observe(100,"cc",16.4,3.0)

    def test_recipe_is_versioned_configurable_and_non_actuating(self):
        with self.assertRaises(ValueError):
            HybridDeltaTrialRecipe(schema_version=2)
        self.assertEqual(HybridDeltaTrialRecipe().cc_delta_abs_v,0.10)
        self.assertEqual(HybridDeltaTrialRecipe().cv_delta_relative,0.30)
        self.assertEqual(HybridDeltaTrialRecipe().sustained_seconds,900)

    def test_transient_qualified_then_reversal_clears_candidate(self):
        d=HybridDeltaTrial()
        results=[]
        for t in range(0,3300,30):
            v=16.65-min(t,2100)*0.16/2100
            if t>2100:
                v+=0.15*(t-2100)/1200
            results.append(d.observe(t,"cc",v,3.06))
        self.assertNotEqual(results[-1].status,"candidate")
        self.assertEqual(results[-1].sustained_s,0)
