import tempfile
import unittest
from pathlib import Path
from runtime.charge.delta_comparison import compare_delta
from runtime.charge.dryrun_plot import plot_scenario
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.scenario_dryrun import simulate_recipe


class ComparisonTests(unittest.IsolatedAsyncioTestCase):
    def test_old_vs_d175_cc_and_cv_on_explicit_modes(self):
        cc=[{'at_s':t,'mode':'cc','voltage_v':16.65-0.18*t/2700,
             'current_a':3.06,'temperature_c':26.0} for t in range(0,2701,30)]
        result=compare_delta(cc)
        self.assertEqual(result['valid_samples'],91)
        self.assertIsNotNone(result['first_d175_candidate_at_s'])
        self.assertFalse(result['physical_actuation'])
        self.assertTrue(all(not row['d175_eligible_to_stop'] for row in result['events']))
        cv=[{'at_s':t,'mode':'cv','voltage_v':14.7,
             'current_a':1+0.7*t/2700,'temperature_c':26.0} for t in range(0,2701,30)]
        result=compare_delta(cv)
        self.assertIsNotNone(result['first_d175_candidate_at_s'])
        self.assertTrue(result['comparison_only'])

    def test_mode_change_and_invalid_sample_are_not_inferred(self):
        rows=[{'at_s':t,'mode':'cc','voltage_v':16.6,'current_a':3,
               'temperature_c':25} for t in range(0,601,30)]
        rows.append({'at_s':630,'mode':'unknown','voltage_v':16.6,'current_a':3,'temperature_c':25})
        rows.extend({'at_s':t,'mode':'cv','voltage_v':14.7,'current_a':1,'temperature_c':25}
                    for t in range(660,1201,30))
        result=compare_delta(rows)
        self.assertEqual(result['invalid_samples'],1)
        self.assertIsNone(result['first_d175_candidate_at_s'])
        self.assertEqual(result['events'][-1]['mode'],'cv')

    async def test_export_scenario_graph_and_reject_untrusted_report(self):
        recipe=parse_recipe({'id':'plot-test','version':1,'steps':[
            {'action':'set','params':{'voltage_v':14.6,'current_a':1.0},'until':{'after_seconds':2}},
            {'action':'off','params':{},'until':{'after_seconds':2}},
        ]},max_voltage_v=15.5,max_current_a=7.2)
        report=await simulate_recipe(recipe,horizon_s=8,tick_s=2)
        with tempfile.TemporaryDirectory() as d:
            target=plot_scenario(report,Path(d)/'uit.png')
            self.assertTrue(target.read_bytes().startswith(b'\\x89PNG'.decode('unicode_escape').encode('latin1')))
            self.assertGreater(target.stat().st_size,1000)
            with self.assertRaises(ValueError):
                plot_scenario({'samples':report['samples']},Path(d)/'bad.png')
