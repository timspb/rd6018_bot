"""Model-bounded nonrenewable FINISH edge limit, no real physical grant."""
from dataclasses import replace
import unittest

from runtime.safety.finish_watchdog_budget import reserve_finish_watchdog_ms
from tests.test_d08_manufacturer_finish_program import program


class FinishEdgeBudgetTests(unittest.TestCase):
    def test_stricter_model_wh_budget_wins_over_wall_and_firmware(self):
        p=program()
        budget=reserve_finish_watchdog_ms(
            p,qualified_through_off_upper_s=15.)
        self.assertEqual(budget,2880551)
        worst=(budget/1000+15.)*p.current_upper_a/3600
        self.assertLess(worst,p.max_charge_ah)
        self.assertLess((budget/1000+15.)*
                        p.voltage_upper_v*p.current_upper_a/3600,
                        p.max_charge_wh)
        self.assertLess(budget/1000+15,p.max_possible_on_s)

    def test_no_model_headroom_fails_closed(self):
        p=replace(program(),max_wall_s=20.,max_possible_on_s=19.,
                  endpoint_hold_s=1.)
        self.assertIsNone(reserve_finish_watchdog_ms(
            p,qualified_through_off_upper_s=15.))

    def test_firmware_cap_and_no_latency_proof(self):
        self.assertIsNone(reserve_finish_watchdog_ms(
            program(),qualified_through_off_upper_s=0.))
        self.assertEqual(reserve_finish_watchdog_ms(
            program(),qualified_through_off_upper_s=15.,
            installed_firmware_max_ms=120000),120000)


if __name__=="__main__":
    unittest.main()
