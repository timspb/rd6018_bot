"""D08: obsolete AGM timeout override remains readable, never executable."""
import tempfile
import unittest

from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.native_recipe_session import (
    require_supported_native_execution, select_native_recipe_version,
)
from runtime.charge.decisions import AuthorityAction
from runtime.charge.strategy.main_authority import decide_main_transition
from recovery_policy import RecoveryDecision


class AGMTimeoutTailOverrideTests(unittest.TestCase):
    def test_historical_override_is_readable_but_cannot_start(self):
        with tempfile.TemporaryDirectory() as root:
            library = NativeRecipeDraftLibrary(root)
            draft = library.save("agm_copy", 1, {
                "schema": 1, "base_recipe_id": "native_agm_recovery",
                "execution_kind": "native_authority",
                "overrides": {"charge.main.agm_timeout_tail_current_a": 0.35},
            })
            self.assertEqual(library.load("agm_copy", 1), draft)
            with self.assertRaises(ValueError):
                require_supported_native_execution(draft)
            with self.assertRaises(ValueError):
                select_native_recipe_version(library, "agm_copy", 1,
                                             profile="AGM", intent="recovery")
            library.save("agm_copy", 2, {
                "schema": 1, "base_recipe_id": "native_agm_recovery",
                "execution_kind": "native_authority", "overrides": {},
            })
            selection = select_native_recipe_version(library, "agm_copy", 2,
                                                       profile="AGM", intent="recovery")
            self.assertEqual(selection.version, 2)

    def test_timeout_never_escalates_to_mix(self):
        for mode in (False, True):
            result = decide_main_transition(
                profile="AGM", intent="recovery", first_stage=None,
                policy_decision=RecoveryDecision.CONTINUE,
                seconds_since_current_min=None, required_tail_hold_s=7200,
                main_elapsed_s=100, main_limit_s=100,
                current_a=0.1, is_cv=mode,
            )
            self.assertEqual(result.action, AuthorityAction.STOP_AND_DIAGNOSE)
            self.assertEqual(result.reason, "main_timeout_recovery_review")

    def test_efb_cannot_save_agm_specific_threshold(self):
        with tempfile.TemporaryDirectory() as root:
            library = NativeRecipeDraftLibrary(root)
            with self.assertRaises(ValueError):
                library.save("efb_copy", 1, {
                    "schema": 1, "base_recipe_id": "native_efb_recovery",
                    "execution_kind": "native_authority",
                    "overrides": {"charge.main.agm_timeout_tail_current_a": 0.35},
                })
