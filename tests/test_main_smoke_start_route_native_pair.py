"""Production START rejects partial native recipe identities before physical preflight."""
RD6018_TEST_TIER = "software"
RD6018_TEST_PLATFORM = "windows"

import unittest
from application.intents import OperatorIntent, OperatorIntentKind
from application.production_start_execution_port import ProductionStartMode
from application.production_start_route import ProductionStartRouteAdapter
from pb_domain import BatteryCondition, ChargeIntent


class NativeIdentityBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_identity_requires_complete_strict_pair(self):
        basic = {
            "profile": "Ca/Ca", "capacity_ah": 72.0,
            "intent": ChargeIntent.NORMAL, "condition": BatteryCondition.UNKNOWN,
        }
        bad = (
            {"native_recipe_name": "leoch72_main_1a_smoke"},
            {"native_recipe_version": 1},
            {"native_recipe_name": "", "native_recipe_version": 1},
            {"native_recipe_name": "leoch72_main_1a_smoke", "native_recipe_version": True},
            {"native_recipe_name": "leoch72_main_1a_smoke", "native_recipe_version": 0},
        )
        route = ProductionStartRouteAdapter(object(), mode=ProductionStartMode.DRY_RUN)
        for fields in bad:
            with self.subTest(fields=fields):
                intent = OperatorIntent(
                    OperatorIntentKind.START_CHARGE, "physical_test", "operator",
                    {**basic, **fields},
                )
                result = await route.submit(intent)
                self.assertFalse(result.accepted)
                self.assertEqual(result.reason, "invalid_native_recipe_identity")


if __name__ == "__main__":
    unittest.main()
