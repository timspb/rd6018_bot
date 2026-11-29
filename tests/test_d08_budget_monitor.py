"""Pure conservative in-flight deadline checks; synthetic clocks only."""
from dataclasses import replace
import unittest
from runtime.charge.strategy.recovery_budget_monitor import check_inflight_budget
from runtime.charge.strategy.recovery_budget_ledger import reserve_exposure
from tests.test_d08_recovery_budget_ledger import fixture,clock,proposal


class BudgetMonitorTests(unittest.TestCase):
    def test_active_deadline_includes_margin_before_off(self):
        ledger=reserve_exposure(replace(fixture(),reviewed=True),proposal(t=10.))
        for t,margin in ((10.,2.),(37.,2.)):
            check_inflight_budget(ledger,phase_id="desulf",elapsed=clock(t),off_upper_s=margin)
        for t,margin in ((38.,2.),(41.,1.),(37.,3.)):
            with self.subTest(t=t,margin=margin),self.assertRaisesRegex(ValueError,"containment_deadline"):
                check_inflight_budget(ledger,phase_id="desulf",elapsed=clock(t),off_upper_s=margin)
        for elapsed,margin in ((clock(9.),2.),(clock(20.,epoch="new"),2.),(None,2.),
                               (clock(20.),None),(clock(20.),float("inf"))):
            with self.subTest(elapsed=elapsed,margin=margin),self.assertRaises(ValueError):
                check_inflight_budget(ledger,phase_id="desulf",elapsed=elapsed,off_upper_s=margin)
        for phase in (None,"main"):
            with self.assertRaises(ValueError):
                check_inflight_budget(ledger,phase_id=phase,elapsed=clock(20.),off_upper_s=2.)
    def test_off_pause_program_wall_and_missing_reservation(self):
        ledger=replace(fixture(),reviewed=True)
        check_inflight_budget(ledger,phase_id=None,elapsed=clock(499.),off_upper_s=2.)
        with self.assertRaisesRegex(ValueError,"program_wall_exhausted"):
            check_inflight_budget(ledger,phase_id=None,elapsed=clock(500.),off_upper_s=2.)
        with self.assertRaisesRegex(ValueError,"active_phase_unreserved"):
            check_inflight_budget(ledger,phase_id="desulf",elapsed=clock(1.),off_upper_s=2.)
