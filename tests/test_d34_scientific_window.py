"""Actual bounded predicate horizon, not the global stage duration."""
from unittest import TestCase
from application.research_observation_window import scientific_window_horizon


class ScientificWindow(TestCase):
    def test_nested_compound_keeps_maximum_leaf_window_not_stage_duration(self):
        stage={
            "limits":{"max_s":43200.,"max_sample_gap_s":10.},
            "completion":{"goal":{"all":[
                {"field":"current_a","source":"native_rd","op":"lte",
                 "value":1.,"hold_s":90.,"max_gap_s":15.},
                {"any":[
                    {"field":"voltage_v","source":"native_rd","op":"slope_lte",
                     "value":.00001,"window_s":180.,"max_gap_s":30.},
                    {"stage":"diagnose","status":"COMPLETED"},
                ]},
            ]}},
        }
        self.assertEqual(scientific_window_horizon(stage),180.)

    def test_stage_without_custom_goal_still_retains_fresh_native_gap(self):
        self.assertEqual(scientific_window_horizon(
            {"operation":"native","limits":{"max_s":86400.,
             "max_sample_gap_s":20.}}),20.)
