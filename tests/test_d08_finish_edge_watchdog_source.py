"""Source-only edge FINISH watchdog contract without flashing/restarting ESP."""
from __future__ import annotations

from pathlib import Path
import unittest

import yaml


ROOT=Path(__file__).resolve().parents[1]
FIRMWARE=ROOT/"esphome"/"rd6018.yaml"
PACKAGE=ROOT/"esphome"/"packages"/"rd6018_finish_watchdog.yaml"
SAFETY=ROOT/"esphome"/"packages"/"rd6018_safety_lease.yaml"
OWNER=ROOT/"esphome"/"components"/"rd6018_output_owner"/"output_owner.cpp"


class IncludeLoader(yaml.SafeLoader):
    pass


for tag in ("!include","!secret","!lambda"):
    IncludeLoader.add_constructor(tag,lambda loader,node:
                                  loader.construct_scalar(node))


class EdgeFinishWatchdogSourceTests(unittest.TestCase):
    def setUp(self):
        self.firmware=FIRMWARE.read_text(encoding="utf-8")
        self.package=PACKAGE.read_text(encoding="utf-8")
        self.safety=SAFETY.read_text(encoding="utf-8")
        self.owner=OWNER.read_text(encoding="utf-8")
        self.program=yaml.load(self.firmware,Loader=IncludeLoader)
        self.rules=yaml.safe_load(self.package)

    def test_existing_lease_unchanged_and_watchdog_attached(self):
        self.assertIn("finish_watchdog",self.program["packages"])
        self.assertIn("rd6018_finish_watchdog.yaml",
                      self.program["packages"]["finish_watchdog"])
        self.assertEqual(self.program["packages"]["safety_lease"],
                         "packages/rd6018_safety_lease.yaml")
        self.assertIn('rd6018_safety_lease_ttl_ms: "900000"',self.safety)

    def test_armed_deadline_cannot_be_renewed(self):
        actions={a["action"]:a for a in self.program["api"]["actions"]}
        self.assertIn("rd6018_finish_watchdog_arm",actions)
        self.assertIn("rd6018_finish_watchdog_clear",actions)
        self.assertIn("rd6018_finish_watchdog_recover",actions)
        recovery=actions["rd6018_finish_watchdog_recover"]["then"][0]["lambda"]
        self.assertIn("rd6018_finish_watchdog_last_current_rx_ms",recovery)
        self.assertIn("id(rd6018_safety_managed_session)",recovery)
        self.assertIn("rd6018_finish_watchdog_tripped) = false",recovery)
        arm=actions["rd6018_finish_watchdog_arm"]["then"][0]["lambda"]
        clear=actions["rd6018_finish_watchdog_clear"]["then"][0]["lambda"]
        poll=self.rules["interval"][0]["then"][0]["lambda"]
        self.assertIn("id(rd6018_finish_watchdog_inflight)",arm)
        self.assertIn("id(rd6018_finish_watchdog_inflight) = true",arm)
        self.assertIn("id(rd6018_finish_watchdog_start_ms) = now",arm)
        self.assertIn("id(rd6018_finish_watchdog_budget_ms) = (uint32_t) budget_ms",arm)
        self.assertNotIn("safety_last_renew_ms) = now",arm)
        self.assertIn("millis()",poll)
        self.assertIn("elapsed >= id(rd6018_finish_watchdog_budget_ms)",poll)
        self.assertIn("id(rd6018_finish_watchdog_tripped) = true",poll)
        self.assertIn("!id(rd6018_finish_watchdog_seen_on)",clear)
        self.assertIn("id(rd6018_safety_output_on_readback)",clear)
        self.assertIn("id(rd6018_finish_watchdog_request_id) !=",clear)

    def test_expiry_retry_off_and_output_on_inhibition(self):
        interval=self.rules["interval"][0]
        self.assertEqual(interval["interval"],"1s")
        self.assertEqual(interval["then"][1]["if"]["then"][0]["switch.turn_off"],
                         "rd6018_output_public")
        self.assertIn("this->finish_on_blocked_",self.owner)
        self.assertIn('this->publish_("REJECTED_FINISH_EXPIRED")',self.owner)
        boot=self.rules["esphome"]["on_boot"]["then"][0]["lambda"]
        self.assertIn("id(rd6018_finish_watchdog_inflight)",boot)
        self.assertIn("set_finish_on_blocked(true)",boot)

    def test_native_r18_must_see_on_before_guarded_clear(self):
        self.assertIn("rd6018_finish_watchdog_seen_on) = true",self.package)
        self.assertIn("id(rd6018_finish_watchdog_seen_on) = false",
                      self.firmware)


if __name__=="__main__":
    unittest.main()
