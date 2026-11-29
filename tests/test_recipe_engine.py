import unittest

from pb_domain import (
    BatteryChemistry,
    BatteryCondition,
    BatteryIdentity,
    ChargeContext,
    ChargeIntent,
)
from recipe_engine import select_recipe_envelope


def context(chemistry, intent, condition=BatteryCondition.HEALTHY, capacity=70):
    return ChargeContext(
        BatteryIdentity("b1", chemistry, capacity),
        intent,
        condition,
    )


class RecipeEngineTests(unittest.TestCase):
    def test_normal_separates_main_from_recovery_while_diagnostic_is_fixed(self):
        normal = select_recipe_envelope(
            context(BatteryChemistry.AGM, ChargeIntent.NORMAL)
        )
        diagnostic = select_recipe_envelope(
            context(BatteryChemistry.AGM, ChargeIntent.DIAGNOSTIC)
        )
        recovery = select_recipe_envelope(
            context(BatteryChemistry.AGM, ChargeIntent.RECOVERY)
        )
        self.assertAlmostEqual(normal.voltage_ceiling_v, 15.6)
        self.assertEqual(recovery.voltage_ceiling_v, 16.3)
        self.assertEqual(diagnostic.voltage_ceiling_v, 15.0)
        self.assertFalse(normal.allows_voltage(16.3))
        self.assertFalse(diagnostic.allows_voltage(16.3))

    def test_efb_normal_cannot_inherit_recovery_range(self):
        normal = select_recipe_envelope(
            context(BatteryChemistry.EFB, ChargeIntent.NORMAL)
        )
        self.assertAlmostEqual(normal.voltage_ceiling_v, 15.4)
        self.assertFalse(normal.allows_voltage(16.5))
        self.assertFalse(normal.allows_voltage(17.5))

    def test_recovery_main_and_hv_bound_distinct_existing_mix_explicit(self):
        from recipe_engine import select_existing_mix_envelope
        from application.production_target_policy import bound_target
        for chemistry, ordinary, hv in (
            (BatteryChemistry.CA_CA, 15.3, 16.5),
            (BatteryChemistry.EFB, 15.4, 16.5),
            (BatteryChemistry.AGM, 15.6, 16.3),
        ):
            with self.subTest(chemistry=chemistry):
                recovery = select_recipe_envelope(context(chemistry, ChargeIntent.RECOVERY))
                self.assertAlmostEqual(recovery.main_voltage_ceiling_v, ordinary)
                self.assertAlmostEqual(recovery.voltage_ceiling_v,hv)
                self.assertAlmostEqual(bound_target((17.,1.),recovery,hv=False)[0],ordinary)
                self.assertAlmostEqual(bound_target((17.,1.),recovery,hv=True)[0],hv)
                normal = select_recipe_envelope(context(chemistry, ChargeIntent.NORMAL))
                legacy = select_existing_mix_envelope(context(chemistry, ChargeIntent.NORMAL))
                self.assertAlmostEqual(normal.voltage_ceiling_v,ordinary)
                self.assertAlmostEqual(legacy.voltage_ceiling_v,hv)
                self.assertAlmostEqual(legacy.main_voltage_ceiling_v,ordinary)
                self.assertIn("existing_mix",legacy.recipe_id)

    def test_efb_expert_flag_does_not_create_unsupported_17_5_envelope(self):
        ordinary = select_recipe_envelope(
            context(BatteryChemistry.EFB, ChargeIntent.CONDITIONING),
            expert_high_voltage=False,
        )
        expert_flagged = select_recipe_envelope(
            context(BatteryChemistry.EFB, ChargeIntent.CONDITIONING),
            expert_high_voltage=True,
        )
        self.assertEqual(ordinary.voltage_ceiling_v, 16.5)
        self.assertEqual(expert_flagged.voltage_ceiling_v, 16.5)
        self.assertFalse(expert_flagged.expert_authorized)
        self.assertIn("no generic expert extension", expert_flagged.rationale.lower())
        self.assertFalse(expert_flagged.allows_voltage(17.2))

    def test_generic_pb_hv_current_envelope_matches_max_implemented_mix_rate(self):
        for chemistry in (
            BatteryChemistry.AGM,
            BatteryChemistry.EFB,
            BatteryChemistry.CA_CA,
            BatteryChemistry.FLOODED,
        ):
            env = select_recipe_envelope(
                context(chemistry, ChargeIntent.CONDITIONING, capacity=100),
                expert_high_voltage=True,
            )
            self.assertAlmostEqual(env.hv_current_limit_a, 3.0)

    def test_current_limits_are_capacity_relative_and_hardware_capped(self):
        efb = select_recipe_envelope(
            context(BatteryChemistry.EFB, ChargeIntent.CONDITIONING, capacity=100),
            expert_high_voltage=True,
        )
        self.assertAlmostEqual(efb.main_current_limit_a, 10.0)
        self.assertAlmostEqual(efb.hv_current_limit_a, 3.0)
        huge = select_recipe_envelope(
            context(BatteryChemistry.EFB, ChargeIntent.CONDITIONING, capacity=500),
            expert_high_voltage=True,
        )
        self.assertEqual(huge.main_current_limit_a, 12.0)
        self.assertEqual(huge.hv_current_limit_a, 12.0)

    def test_custom_can_still_use_explicit_outer_17_5_ceiling(self):
        custom = select_recipe_envelope(
            context(BatteryChemistry.CUSTOM, ChargeIntent.CONDITIONING),
            expert_high_voltage=True,
            custom_voltage_ceiling_v=17.5,
        )
        self.assertEqual(custom.voltage_ceiling_v, 17.5)
        self.assertTrue(custom.expert_authorized)

    def test_rehydrated_state_is_context_only_not_transition_override(self):
        env = select_recipe_envelope(
            context(
                BatteryChemistry.AGM,
                ChargeIntent.RECOVERY,
                BatteryCondition.REHYDRATED,
            )
        )
        self.assertEqual(env.condition, BatteryCondition.REHYDRATED)
        self.assertIn("rehydrated", env.rationale.lower())


if __name__ == "__main__":
    unittest.main()
