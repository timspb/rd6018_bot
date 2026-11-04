"""Policy-only stage checkpoint simulation: no pretend physical MAIN/MIX sequence."""
import unittest
from recovery_policy import RecoveryDecision
from runtime.charge.programs.native_recipe_policy import native_policy
from runtime.charge.strategy.main_authority import decide_main_transition
from runtime.charge.strategy.mix import decide_mix_transition


class NativePolicyReplayTests(unittest.TestCase):
    def test_main_checkpoints_reuse_actual_ca_efb_policy(self):
        for profile in ('ca_ca', 'efb'):
            name = f'native_{profile}_recovery'
            policy = native_policy(name)
            inputs = dict(first_stage=None, policy_decision=RecoveryDecision.CONTINUE,
                          seconds_since_current_min=None, required_tail_hold_s=3600,
                          main_elapsed_s=7200, main_limit_s=3600,
                          current_a=0.7, is_cv=True)
            observed = policy.main_decision(**inputs)
            canonical = decide_main_transition(profile=policy.description.profile,
                                               intent=policy.description.intent, **inputs)
            self.assertEqual(observed, canonical)
            self.assertEqual(observed.action.value, 'enter_mix')

    def test_mix_hold_checkpoints_reuse_actual_policy(self):
        policy = native_policy('native_efb_recovery')
        for at_s in (120, 240, 360):
            kw = dict(policy_decision=RecoveryDecision.CONTINUE,
                      active_elapsed_s=at_s, finish_hold_started_at=120,
                      now_s=at_s, authority_limit_s=3600, finish_hold_s=240)
            self.assertEqual(policy.mix_decision(**kw),
                             decide_mix_transition(profile='EFB', **kw))
        result=policy.mix_decision(policy_decision=RecoveryDecision.CONTINUE,
                                   active_elapsed_s=360, finish_hold_started_at=120,
                                   now_s=360, authority_limit_s=3600, finish_hold_s=240)
        self.assertEqual(result.action.value,'complete_to_safe_wait')
