"""Budget marker is part of existing runner's durable state, not an ON grant."""
from dataclasses import replace
from pathlib import Path
import json
import tempfile
import unittest
from application.recipe_budget_identity import bind_or_verify_budget
from application.recipe_session_lifecycle import RecipeSession
from application.recipe_execution_adapter import RecipeExecutionIdentity
from application.recovery_budget_runner import ReviewedRecipeBudget
from runtime.charge.evidence.service_assessment import SessionServiceReview
from runtime.charge.programs.recipe_schema import parse_recipe
from runtime.charge.programs.recipe_runner import RunnerState,tick,confirm
from runtime.charge.programs.recipe_runner_store import save_runner,load_runner
from runtime.charge.programs.recipe_dispatch import ActionReceipt
from runtime.charge.strategy.recovery_budget_ledger import BudgetIdentity


class BudgetIdentityTests(unittest.TestCase):
    def setUp(self):
        self.recipe=parse_recipe({"id":"fixture","version":1,"steps":[
            {"action":"set","params":{"voltage_v":14.5,"current_a":1.},
             "until":{"after_seconds":10}}]},max_voltage_v=15.5,max_current_a=7.2)
        self.session=RecipeSession(self.recipe,RecipeExecutionIdentity("session","trace"))
        self.identity=BudgetIdentity("session","battery",1,"step:fixture:1",self.recipe.digest)
        self.review=SessionServiceReview(1,"session","battery","recovery","step:fixture:1")
        self.context=ReviewedRecipeBudget(self.identity,self.review,lambda x:None,None)

    def test_marker_survives_pending_confirmation_and_legacy_document(self):
        bound=bind_or_verify_budget(self.session,self.context)
        self.assertEqual(bound.state.budget_identity,self.identity)
        pending=tick(self.recipe,bound.state,now_s=100.,measurements={})
        active=confirm(pending.state,ActionReceipt(pending.command.action_id,True,True,False),confirmed_at_s=100.)
        self.assertEqual(active.budget_identity,self.identity)
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"runner.json"
            save_runner(path,self.recipe,active)
            self.assertEqual(load_runner(path,self.recipe),active)
            with self.assertRaisesRegex(ValueError,"budget identity mismatch"):
                save_runner(path,self.recipe,replace(active,budget_identity=replace(self.identity,recipe_scope="step:other:1")))
            # Older unreviewed documents have no marker.
            save_runner(path,self.recipe,replace(active,budget_identity=None))
            raw=json.loads(path.read_text())
            raw["state"].pop("budget_identity")
            path.write_text(json.dumps(raw))
            self.assertIsNone(load_runner(path,self.recipe).budget_identity)
    def test_binding_is_immutable_after_progress(self):
        bound=bind_or_verify_budget(self.session,self.context)
        pending=tick(self.recipe,bound.state,now_s=100.,measurements={})
        active=replace(bound,state=pending.state)
        with self.assertRaisesRegex(ValueError,"context_missing"):
            bind_or_verify_budget(active,None)
        changed=replace(self.context,identity=replace(self.identity,review_id=2),review=replace(self.review,review_id=2))
        with self.assertRaisesRegex(ValueError,"identity_changed"):
            bind_or_verify_budget(active,changed)
        with self.assertRaisesRegex(ValueError,"cannot_bind_after_progress"):
            bind_or_verify_budget(replace(active,state=replace(active.state,budget_identity=None)),self.context)
        self.assertEqual(bind_or_verify_budget(active,self.context),active)
