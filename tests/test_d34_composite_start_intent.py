"""D34 exact published composition selection through ORIGINAL operator route."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
import unittest

from application.intents import OperatorIntent,OperatorIntentKind
from application.production_start_route import ProductionStartRouteAdapter
from tests.test_production_start_route import _App,_intent


class _CapturePort:
    def __init__(self):
        self.calls=[]
    async def submit_active(self,plan,*,trace_id,execution_metadata):
        self.calls.append((plan,trace_id,execution_metadata))
        return SimpleNamespace(accepted=True,reason="original_start_forwarded")


class CompositeStartIntentTests(unittest.TestCase):
    def tearDown(self):
        import database
        asyncio.run(database.close_db())

    def test_operator_routes_immutable_program_identity_to_one_original_owner(self):
        port=_CapturePort()
        data=dict(_intent().parameters)
        data["research_program_id"]="nir_single_start"
        data["research_program_version"]=4
        request=OperatorIntent(OperatorIntentKind.START_CHARGE,"telegram",
                               "operator-1",data)
        result=asyncio.run(ProductionStartRouteAdapter(
            _App(),port=port).submit(request))
        self.assertTrue(result.accepted,result.reason)
        self.assertEqual(len(port.calls),1)
        plan,trace,metadata=port.calls[0]
        self.assertEqual(metadata["intent_metadata"]["research_program_id"],
                         "nir_single_start")
        self.assertEqual(metadata["intent_metadata"]["research_program_version"],4)
        self.assertEqual(metadata["intent_metadata"]["user_recipe_id"],None)
        self.assertEqual(metadata["intent_metadata"]["native_recipe_name"],None)
        self.assertEqual(trace,result.trace_id)

    def test_partial_or_mixed_recipe_identity_rejected_before_actuation(self):
        cases=[
            {"research_program_id":"nir_single_start"},
            {"research_program_id":"nir_single_start",
             "research_program_version":0},
            {"research_program_id":"nir_single_start",
             "research_program_version":1,
             "user_recipe_id":"standalone"},
            {"research_program_id":"nir_single_start",
             "research_program_version":1,
             "native_recipe_name":"copy"},
        ]
        for change in cases:
            with self.subTest(change=change):
                values=dict(_intent().parameters)
                values.update(change)
                port=_CapturePort()
                result=asyncio.run(ProductionStartRouteAdapter(
                    _App(),port=port).submit(OperatorIntent(
                        OperatorIntentKind.START_CHARGE,"telegram",
                        "operator-1",values)))
                self.assertFalse(result.accepted)
                self.assertEqual(port.calls,[])


if __name__=="__main__":
    unittest.main()
