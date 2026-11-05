"""No real Telegram or physical charger: user-facing containment evidence."""
from pathlib import Path
from types import SimpleNamespace
import unittest

from application.main_guard_alerts import (
    format_main_guard_containment_alert, main_guard_incident_payload,
)


def incident(off: bool = True):
    return SimpleNamespace(
        verified=False, off_confirmed=off, hardware_write_invoked=True,
        reason="MainGuardExecutionFault:postflight_guard_ack_rejected:OCP_readback_mismatch",
        diagnostic={
            "ocp_readback_a": 1.38, "ocp_expected_a": 1.35,
            "iset_readback_a": 1.25, "iset_target_a": 1.25,
            "confidential_token": "must-not-appear",
        },
    )


class MainGuardAlertsTests(unittest.TestCase):
    def test_verified_off_alert_names_actual_readback_and_quarantine(self):
        text = format_main_guard_containment_alert(incident())
        self.assertIn("ЗАРЯД ПРЕРВАН", text)
        self.assertIn("Output OFF подтверждён", text)
        self.assertIn("1.38", text)
        self.assertIn("1.35", text)
        self.assertIn("D084", text)
        self.assertNotIn("confidential_token", text)
        self.assertNotIn("must-not-appear", text)

    def test_failed_off_never_claims_verified_containment(self):
        text = format_main_guard_containment_alert(incident(off=False))
        self.assertIn("НЕ ПОДТВЕРЖДЁН", text)
        self.assertNotIn("Output OFF подтверждён", text)

    def test_payload_bounded_and_no_credentials(self):
        data = main_guard_incident_payload(incident())
        self.assertEqual(data["reason_code"], "ocp_readback_mismatch")
        self.assertEqual(data["ocp_expected_a"], 1.35)
        self.assertTrue(data["output_off_confirmed"])
        self.assertNotIn("confidential_token", str(data))

    def test_verified_result_is_never_an_alarm(self):
        with self.assertRaises(ValueError):
            format_main_guard_containment_alert(SimpleNamespace(verified=True))

    def test_runtime_wires_operator_notice_in_failed_guard_branch(self):
        source = (Path(__file__).resolve().parents[1]
                  / "runtime/production_runtime.py").read_text(encoding="utf-8")
        needle = 'format_main_guard_containment_alert(outcome)'
        self.assertIn(needle, source)
        self.assertIn('event="guard_containment"', source)
        self.assertIn('critical=True', source[source.index(needle):source.index(needle) + 150])


if __name__ == "__main__":
    unittest.main()
