"""Native budget positive paths run ONLY through synthetic hardware model."""
import unittest
from tools.d08_native_scientific_emulator import (
    run_synthetic_native_model,SYNTHETIC_STAGES,
)


class ScientificNativeModelTests(unittest.TestCase):
    def test_synthetic_full_program_reentry_restart_and_terminal_storage_off(self):
        result=run_synthetic_native_model()
        self.assertEqual(result.phases,SYNTHETIC_STAGES)
        self.assertEqual(result.phases.count("native:MAIN"),3)
        self.assertEqual(result.phases.count("native:DESULFATION"),2)
        self.assertEqual(result.adaptive_rules,("P09","P11"))
        self.assertEqual(result.spent_attempts,len(SYNTHETIC_STAGES))
        self.assertEqual(result.restarts,1)
        self.assertTrue(result.retired)
        self.assertTrue(result.terminal_output_off)
        self.assertIsNone(result.invalid_reason)
        self.assertGreater(result.spent_upper_s,0)
        self.assertFalse(result.metadata()["physical_start_authorized"])
        self.assertTrue(result.metadata()["synthetic_hardware_only"])

    def test_failed_fake_off_prevents_reentry_and_terminal_completion(self):
        for at in (0,2,7):
            with self.subTest(failed_at=at):
                result=run_synthetic_native_model(failed_off_at=at)
                self.assertEqual(result.spent_attempts,at+1)
                self.assertFalse(result.terminal_output_off)
                self.assertFalse(result.retired)
                self.assertEqual(result.invalid_reason,"unknown_exposure_or_off")

    def test_restart_can_occur_at_each_fully_off_checkpoint(self):
        for at in range(len(SYNTHETIC_STAGES)):
            with self.subTest(restart_at=at):
                result=run_synthetic_native_model(restart_at=at)
                self.assertTrue(result.retired)
                self.assertEqual(result.restarts,1)


if __name__=="__main__":
    unittest.main()
