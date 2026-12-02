"""Exact separate FINISH software completion joins the original D18 evidence."""
from __future__ import annotations

from dataclasses import replace
import unittest

from application.separate_finish_charge_completion import (
    qualify_separate_finish_full_charge,
)
from application.manufacturer_finish_existing_owner import (
    FinishExistingOwner,make_reviewed_finish_recipe,
)
from application.recipe_session_lifecycle import RecipeSession
from application.recipe_execution_adapter import RecipeExecutionIdentity
from runtime.charge.programs.recipe_engine import StepState
from runtime.charge.programs.recipe_runner import RunnerState
from runtime.charge.evidence.manufacturer_finish_review import FinishRequirement
from tests.test_d08_model_charge_preparation_status import ChargePreparationTests
from tests.test_d08_manufacturer_finish_program import program


class ReviewedSeparateFinishPositiveTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fixture=ChargePreparationTests(methodName="test_real_model_review_main_only_does_not_make_capacity_ready")
        fixture.setUp()
        self.battery,self.session,self.review=fixture.battery,fixture.session,fixture.review
        method=replace(fixture.finish,requirement=FinishRequirement.SEPARATE_FINISH_REQUIRED,
                       evidence_reference=program().source_reference,
                       program=program())
        self.review=replace(self.review,evidence=replace(
            self.review.evidence,manufacturer_finish_review=method))
        self.recipe=make_reviewed_finish_recipe(
            method,battery=self.battery,recipe_id="finish_model",
            version=1,max_voltage_v=15.5,max_current_a=7.2)
        self.owner=FinishExistingOwner(
            method,"finish-s2",self.battery.battery_id,self.recipe.digest,
            endpoint_off_requested=True,endpoint_off_verified=True)
        self.runner=RecipeSession(
            self.recipe,RecipeExecutionIdentity("finish-s2","trace-s2"),
            RunnerState(
                step=StepState(self.recipe.digest,len(self.recipe.steps),1800.),
                completed=True,
            ),
        )
        self.calls=[]
        self.params=dict(
            battery=self.battery,terminal_main=self.session,
            current_review=self.review,finish_owner=self.owner,
            finish_session=self.runner,
            finish_off_reference="execution-port-off:finish-native-r18",
            finish_off_observed_at_s=1801.,
            independent_method_review=self.accept,
        )

    def accept(self,*args):
        self.calls.append(args)
        return "independent:model-full:finish-measured"

    async def test_real_recipe_completed_and_independent_method_review_yields_original_d18_type(self):
        charge=await qualify_separate_finish_full_charge(**self.params)
        self.assertIsNotNone(charge)
        self.assertTrue(charge.valid_for(self.battery.battery_id))
        self.assertEqual(charge.charge_session_reference,"s1")
        self.assertEqual(charge.completed_at_s,1801.)
        self.assertEqual(charge.physical_off_reference,
                         "execution-port-off:finish-native-r18")
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.calls[0][2:],(
            "s1","finish-s2",
            "execution-port-off:simulated-native-proof",
            "execution-port-off:finish-native-r18",1801.))

    async def test_one_original_normal_session_finish_qualifies_d18(self):
        same_sid=self.session["v2_trace_session_id"]
        physical_terminal={
            **self.session,
            "saved_at":1800.,
            "normal_terminal_off_observed_v1":{
                **self.session["normal_terminal_off_observed_v1"],
                "observed_at_s":1801.,
                "off_witness":"execution-port-off:finish-native-r18",
            },
        }
        owner=replace(
            self.owner,session_id=same_sid,
            physical_guard_source_reference="physical-edge:virtual-hard-limit",
            endpoint_off_witness_reference="execution-port-off:finish-endpoint",
            terminal_off_witness_reference="execution-port-off:finish-native-r18",
        )
        runner=replace(
            self.runner,identity=RecipeExecutionIdentity(same_sid,same_sid))
        arguments={
            **self.params,"terminal_main":physical_terminal,
            "finish_owner":owner,"finish_session":runner,
            "main_off_reference":"execution-port-off:original-main-r18",
        }
        result=await qualify_separate_finish_full_charge(**arguments)
        self.assertIsNotNone(result)
        self.assertEqual(result.charge_session_reference,same_sid)
        self.assertEqual(result.physical_off_reference,
                         "execution-port-off:finish-native-r18")
        self.assertEqual(self.calls[0][4],
                         "execution-port-off:original-main-r18")
        for changed in (
            {"main_off_reference":None},
            {"main_off_reference":"execution-port-off:finish-native-r18"},
            {"finish_owner":replace(owner,terminal_off_witness_reference=None)},
            {"finish_owner":replace(owner,physical_guard_source_reference=None)},
            {"terminal_main":{**physical_terminal,"normal_terminal_off_observed_v1":{
                **physical_terminal["normal_terminal_off_observed_v1"],
                "off_witness":"execution-port-off:wrong"}}},
        ):
            with self.subTest(changed=changed):
                self.calls.clear()
                self.assertIsNone(await qualify_separate_finish_full_charge(
                    **(arguments|changed)))
                self.assertEqual(self.calls,[])

    async def test_main_only_cannot_be_substituted_for_required_finish(self):
        self.params["current_review"]=replace(
            self.review,evidence=replace(
                self.review.evidence,manufacturer_finish_review=replace(
                    self.review.evidence.manufacturer_finish_review,
                    requirement=FinishRequirement.MAIN_ONLY,program=None)))
        self.assertIsNone(await qualify_separate_finish_full_charge(**self.params))
        self.assertEqual(self.calls,[])

    async def test_off_request_only_or_unfinished_runner_cannot_qualify(self):
        candidates=(
            {"finish_owner":replace(self.owner,endpoint_off_verified=False)},
            {"finish_owner":replace(self.owner,endpoint_off_requested=False)},
            {"finish_session":replace(self.runner,state=replace(
                self.runner.state,completed=False))},
            {"finish_session":replace(self.runner,state=replace(
                self.runner.state,step=replace(self.runner.state.step,
                                               step_index=1)))},
            {"finish_session":replace(self.runner,restored_inactive=True)},
            {"finish_off_observed_at_s":1600.},
            {"finish_off_observed_at_s":float("nan")},
            {"finish_off_reference":"unverified:off"},
            {"terminal_main":{**self.session,"normal_terminal_off_observed_v1":None}},
        )
        for candidate in candidates:
            with self.subTest(candidate=candidate):
                self.calls.clear()
                self.assertIsNone(await qualify_separate_finish_full_charge(
                    **(self.params|candidate)))
                self.assertEqual(self.calls,[])

    async def test_missing_independent_manufacturer_acceptance_does_not_produce_full(self):
        self.params["independent_method_review"]=lambda *args:None
        self.assertIsNone(await qualify_separate_finish_full_charge(**self.params))


if __name__=="__main__":
    unittest.main()
