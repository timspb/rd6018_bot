"""D34.17 original D18 history avoids returning a discharged battery to use.

No new actuator and no false restoration/SOC/fullness conclusion.
"""
from __future__ import annotations

from copy import deepcopy
from unittest import TestCase

from application.research_postcapacity_return import (
    original_postcapacity_charge_state,
)


def original_history():
    program={
        "battery_id":"virtual:efb",
        "stages":[
            {"id":"diagnose","operation":"diagnostics"},
            {"id":"before","operation":"native"},
            {"id":"load","operation":"capacity"},
            {"id":"bounded_step","operation":"step"},
            {"id":"after","operation":"native"},
            {"id":"after_finish","operation":"finish",
             "method_reference":"model:maker:approved"},
            {"id":"disposition","operation":"disposition"},
        ],
    }
    events=[
        {"stage":"diagnose","outcome":"COMPLETED","observed":{}},
        {"stage":"before","outcome":"COMPLETED","observed":{}},
        {"stage":"load","outcome":"COMPLETED","observed":{
            "discharge":{
                "finalized_result":"FULL_PROTOCOL_RESULT",
                "off_proven":True,
                "rd_off_reference":"physical:rd",
                "bw_off_reference":"physical:bw",
            },
        }},
        {"stage":"bounded_step","outcome":"COMPLETED",
         "verified_off_reference":"execution-port-off:step",
         "observed":{}},
    ]
    native_off={
        "session_id":"virtual:session",
        "battery_id":"virtual:efb",
        "source":"execution_port_native_r18_off",
        "off_witness":"execution-port-off:third",
        "model_full_charge_qualified":False,
        "postcharge_rest_qualified":False,
    }
    after={"stage":"after","outcome":"COMPLETED",
           "verified_off_reference":"execution-port-off:third",
           "observed":{"native_model_terminal":native_off}}
    finish_result={
        "session_id":"virtual:session",
        "battery_id":"virtual:efb",
        "native_stage_id":"after",
        "finish_stage_id":"after_finish",
        "method_reference":"model:maker:approved",
        "method_revision":"v1",
        "main_off_witness":"execution-port-off:main",
        "endpoint_off_witness":"execution-port-off:end",
        "terminal_off_witness":"execution-port-off:third",
        "watchdog_clear_confirmed":True,
    }
    finish={"stage":"after_finish","outcome":"COMPLETED",
            "verified_off_reference":"execution-port-off:third",
            "observed":{"model_finish":finish_result}}
    return program,events,after,finish


class PostCapacityReturnReview(TestCase):
    def test_completed_full_load_is_not_recharge_or_return_to_service(self):
        doc,events,_,_=original_history()
        self.assertEqual(original_postcapacity_charge_state(doc,events),(
            "RECHARGE_REQUIRED","load",None))

    def test_physically_terminated_generic_step_is_not_model_charge(self):
        doc,events,_,_=original_history()
        self.assertEqual(original_postcapacity_charge_state(doc,events)[0],
                         "RECHARGE_REQUIRED")

    def test_only_exact_subsequent_native_and_manufacturer_finish_close_missing_charge(self):
        doc,events,after,finish=original_history()
        self.assertEqual(original_postcapacity_charge_state(
            doc,events+[after])[0],"RECHARGE_REQUIRED")
        self.assertEqual(original_postcapacity_charge_state(
            doc,events+[after,finish]),(
                "MODEL_CHARGE_AFTER_CAPACITY_OBSERVED","load","after"))

    def test_no_capacity_does_not_invent_full_soc(self):
        doc,events,_,_=original_history()
        self.assertEqual(original_postcapacity_charge_state(doc,events[:2]),(
            "NOT_APPLICABLE",None,None))

    def test_tampered_manufacturer_receipts_never_claim_completeness(self):
        doc,events,after,finish=original_history()
        for field,value in (
            ("watchdog_clear_confirmed",False),
            ("terminal_off_witness","execution-port-off:other"),
            ("method_reference","unreviewed:method"),
            ("battery_id","other"),
            ("native_stage_id","before"),
            ("session_id",""),
            ("main_off_witness","execution-port-off:end"),
        ):
            changed=deepcopy(finish)
            changed["observed"]["model_finish"][field]=value
            with self.subTest(field=field):
                self.assertEqual(original_postcapacity_charge_state(
                    doc,events+[after,changed])[0],"RECHARGE_REQUIRED")
        wrong=deepcopy(after)
        wrong["observed"]["native_model_terminal"]["source"]="cached_off"
        self.assertEqual(original_postcapacity_charge_state(
            doc,events+[wrong,finish])[0],"RECHARGE_REQUIRED")
        wrong=deepcopy(after)
        wrong["observed"]["native_model_terminal"]["battery_id"]="other"
        self.assertEqual(original_postcapacity_charge_state(
            doc,events+[wrong,finish])[0],"RECHARGE_REQUIRED")
        wrong=deepcopy(after)
        wrong["observed"]["native_model_terminal"]["model_full_charge_qualified"]=True
        self.assertEqual(original_postcapacity_charge_state(
            doc,events+[wrong,finish])[0],"RECHARGE_REQUIRED")

    def test_next_capacity_invalidates_prior_model_charge(self):
        doc,events,after,finish=original_history()
        second=deepcopy(events[2])
        second["stage"]="load"
        self.assertEqual(original_postcapacity_charge_state(
            doc,events+[after,finish,second])[0],"RECHARGE_REQUIRED")

    def test_invalid_full_capacity_does_not_advertise_return_state(self):
        doc,events,_,_=original_history()
        partial=deepcopy(events)
        partial[2]["observed"]["discharge"]["finalized_result"]="PARTIAL_PROTOCOL_RESULT"
        with self.assertRaisesRegex(ValueError,"CAPACITY"):
            original_postcapacity_charge_state(doc,partial)


if __name__=="__main__":
    import unittest
    unittest.main()
