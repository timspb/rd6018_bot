"""D27-D29 source-only mixed recipe + ONE existing SQLite ledger tests.

All source-only fake data. No BW600/RD execution or A1-A7 acceptance.
Tests instantiate the *actual* budget, recipe and receipt contracts, not
an invented alternate API. Production admission must still reject mixed load.
"""
from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path

import database
from pb_domain import ChargeIntent
from runtime.charge.programs.recipe_schema import parse_recipe, Recipe
from runtime.charge.programs.recipe_engine import StepState, StepDecision, RecipeStepStop
from runtime.charge.programs.recipe_dispatch import propose_action, ActionReceipt
from runtime.charge.programs.recipe_preflight import inspect_recipe
from runtime.charge.programs.recipe_runner import RunnerState, tick, confirm
from runtime.charge.programs.recipe_runner_store import save_runner, load_runner
from runtime.charge.evidence.reviewed_budget_plan import (
    ReviewedBudgetPlan, reviewed_budget_from_document,
)
from runtime.charge.strategy.recovery_budget import DesulfationResearchDomain
from runtime.charge.strategy.recovery_budget_ledger import (
    BudgetIdentity, BudgetPlan, BudgetLedger, ScopeLimits, PhaseLimits,
    ElapsedBounds, ExposureReservation, OffSettlement, ProgramRetirement,
)
from runtime.discharge.mixed_budget import DirectionLimits, project
from runtime.discharge.mixed_plan import MixedPlan, DualOff, check_plan
from application.recovery_budget_store import (
    create_budget, reserve_budget, settle_budget, read_budget, retire_budget,
)


CEILINGS = dict(max_voltage_v=15.5, max_current_a=7.2)


def off():
    return {"action": "off", "params": {}, "until": {"after_seconds": 1}}


def load(mode="cc"):
    target_key, target = {
        "cc": ("target_a", 3.6),
        "cp": ("target_w", 40),
        "cr": ("target_ohm", 4),
    }[mode]
    return {"action": "load_" + mode, "params": {
        target_key: target, "cutoff_v": 10.5, "upper_v": 13.2,
        "current_upper_a": 5, "power_upper_w": 80,
        "local_time_s": 3600, "probe_limit_c": 40, "mos_limit_c": 70,
    }, "until": {"after_seconds": 60}}


def mixed_document(mode="cc", *, include_charge=True):
    stages = [off(), load(mode), off()]
    if include_charge:
        stages.extend(({"action": "set", "params": {
            "voltage_v": 14.4, "current_a": 2,
        }, "until": {"after_seconds": 60}}, off()))
    return {"id": "offline_mixed", "version": 1, "steps": stages}


def fixture(mode="cc", *, include_charge=True,
            caps=DirectionLimits(1., 15., 1., 15.)):
    document = mixed_document(mode, include_charge=include_charge)
    recipe = parse_recipe(document, allow_load_draft=True, **CEILINGS)
    identity = BudgetIdentity(
        "synthetic:session", "synthetic:battery", 1,
        f"step:{recipe.recipe_id}:{recipe.version}", recipe.digest,
    )
    domain = DesulfationResearchDomain("synthetic", 15., 5., 1000., 2., 30.)
    scope = ScopeLimits(domain, 2000., 5)
    active = tuple(PhaseLimits(f"step:{index}", scope)
                   for index, step in enumerate(recipe.steps)
                   if step["action"] in ("set", "load_cc", "load_cp", "load_cr"))
    mixed = MixedPlan(json.dumps({
        "id": recipe.recipe_id, "version": recipe.version, "steps": recipe.steps,
    }), caps, 15.5, 7.2)
    ledger = BudgetLedger(BudgetPlan(identity, scope, active, mixed=mixed),
                          ElapsedBounds("synthetic:epoch", 0., 0., "initial"),
                          "independent OFF of both branches: synthetic")
    return recipe, ledger


def proposal(recipe, index, elapsed_s, duration=90.):
    step = recipe.steps[index]
    action = propose_action(recipe, StepDecision(
        StepState(recipe.digest, index, 0.), False, False,
        step["action"], dict(step["params"]),
    ))
    return ExposureReservation(
        action.action_id, f"step:{index}",
        ElapsedBounds("synthetic:epoch", elapsed_s, elapsed_s, "sample-clock"),
        duration, 15., 5., "synthetic:enforced-bounds",
    )


def dual_off(reservation, t, *, rd_reference=None, bw_reference=None,
             path_reference=None, epoch="synthetic:epoch",
             req_time=None, observation_time=None):
    req_time = t - 1. if req_time is None else req_time
    return OffSettlement(
        reservation.operation_id,
        ElapsedBounds("synthetic:epoch", t, t, "sample-clock"),
        True, f"synthetic:legacy_off:{reservation.phase_id}",
        receipt_key=f"request:{reservation.phase_id}",
        request_started_elapsed_s=req_time,
        dual=DualOff(
            reservation.operation_id,
            rd_reference or f"rd:{reservation.phase_id}",
            bw_reference or f"bw:{reservation.phase_id}",
            path_reference or f"path:{reservation.phase_id}",
            epoch, req_time,
            t if observation_time is None else observation_time,
        ),
    )


class MixedDraftPolicyTests(unittest.TestCase):
    def test_all_three_modes_are_only_pure_drafts(self):
        for mode in ("cc", "cp", "cr"):
            with self.subTest(mode=mode):
                recipe, ledger = fixture(mode)
                self.assertTrue(recipe.draft_only)
                self.assertFalse(inspect_recipe(recipe).admissible_structure)
                self.assertIn("not executable", " ".join(inspect_recipe(recipe).problems))
                self.assertIsNotNone(check_plan(ledger))
                with self.assertRaises(ValueError):
                    parse_recipe(mixed_document(mode), **CEILINGS)
                from runtime.charge.programs.recipe_studio_import import inspect_step_document
                with self.assertRaises(ValueError):
                    inspect_step_document(mixed_document(mode), **CEILINGS)

    def test_forged_draft_marker_also_rejected_by_production_preflight(self):
        recipe, _ = fixture()
        forged = replace(recipe, draft_only=False)
        self.assertFalse(inspect_recipe(forged).admissible_structure)

    def test_changed_digest_and_missing_phase_fail_closed(self):
        recipe, ledger = fixture()
        self.assertEqual(check_plan(ledger), recipe)
        with self.assertRaises(ValueError):
            replace(ledger, plan=replace(
                ledger.plan, identity=replace(
                    ledger.plan.identity, recipe_digest="tampered")))
        with self.assertRaises(ValueError):
            replace(ledger, plan=replace(
                ledger.plan, phases=ledger.plan.phases[:-1]))

    def test_review_roundtrip_and_legacy_read(self):
        recipe, ledger = fixture()
        reviewed = ReviewedBudgetPlan(
            recipe.digest, ledger.plan.program, ledger.plan.phases,
            ("step:1",), "review:synthetic", ledger.plan.mixed,
        )
        original = json.loads(json.dumps(asdict(reviewed)))
        self.assertEqual(reviewed_budget_from_document(original), reviewed)
        self.assertEqual(reviewed.bind(ledger.plan.identity), ledger.plan)
        original.pop("mixed")
        self.assertIsNone(reviewed_budget_from_document(original).mixed)
        self.assertIsNone(reviewed_budget_from_document({
            **original, "mixed": None,
        }).mixed)

    def test_runner_stays_blocked_on_unverified_receipt_and_restart(self):
        recipe, _ = fixture()
        first = tick(recipe, RunnerState(), now_s=0, measurements={})
        self.assertEqual(first.command.operation, "off")
        self.assertEqual(confirm(first.state, ActionReceipt(
            first.command.action_id, True, True, False), confirmed_at_s=0),
            first.state)
        ready = confirm(first.state, ActionReceipt(
            first.command.action_id, True, True, True), confirmed_at_s=0)
        next_command = tick(recipe, ready, now_s=1, measurements={})
        self.assertEqual(next_command.command.operation, "load_cc")
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)/"runner.json"
            save_runner(target, recipe, next_command.state)
            replay = load_runner(target, recipe)
            self.assertEqual(replay, next_command.state)
            self.assertTrue(tick(recipe, replay, now_s=2, measurements={}).blocked)
        with self.assertRaises(ValueError):
            confirm(next_command.state, ActionReceipt(
                "wrong", True, True, False), confirmed_at_s=2)


class MixedLedgerPersistentTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.original_db = database.DB_PATH
        database.DB_PATH = str(Path(self.temp.name)/"existing.sqlite")

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH = self.original_db
        self.temp.cleanup()

    async def test_same_sqlite_journal_reserve_and_replay(self):
        recipe, ledger = fixture()
        identity = ledger.plan.identity
        self.assertEqual((await create_budget(ledger))[0], 0)
        first = proposal(recipe, 1, 0.)
        revision, pending = await reserve_budget(identity, 0, first)
        self.assertEqual(revision, 1)
        self.assertEqual((await read_budget(identity)), (revision, pending))
        self.assertEqual(pending.pending, first)
        rev2, settled = await settle_budget(identity, revision, dual_off(first, 10.))
        self.assertEqual(rev2, 2)
        self.assertIsNone(settled.invalid_reason)
        self.assertEqual(await read_budget(identity), (rev2, settled))
        self.assertGreater(project(settled, recipe)["discharge"].ah, 0)

        second = proposal(recipe, 3, 20.)
        rev3, booked = await reserve_budget(identity, rev2, second)
        self.assertEqual(await read_budget(identity), (rev3, booked))
        self.assertGreater(project(booked, recipe)["charge"].ah, 0)
        with self.assertRaises(ValueError):
            await reserve_budget(identity, rev3, second)
        rev4, settled = await settle_budget(identity, rev3, dual_off(second, 30.))
        self.assertEqual((await read_budget(identity)), (rev4, settled))
        with self.assertRaisesRegex(ValueError, "mixed retirement"):
            await retire_budget(identity, rev4, ProgramRetirement(
                "synthetic terminal", True, "rd-only:off"))

    async def test_dual_off_missing_or_mismatched_invalidates_and_no_new_on(self):
        for failure in ("missing", "operation", "epoch", "stale", "duplicate", "late"):
            with self.subTest(failure=failure):
                # A distinct battery + session each time avoids an accidental
                # reuse of a single active budget's unique review.
                recipe, ledger = fixture()
                identity = replace(ledger.plan.identity,
                    battery_id="synthetic:battery:"+failure,
                    session_id="synthetic:session:"+failure)
                ledger = replace(ledger, plan=replace(ledger.plan, identity=identity))
                await create_budget(ledger)
                first = proposal(recipe, 1, 2.)
                revision, _ = await reserve_budget(identity, 0, first)
                settlement = dual_off(first, 10.)
                if failure == "missing":
                    settlement = replace(settlement, dual=None)
                elif failure == "operation":
                    settlement = replace(settlement, dual=replace(
                        settlement.dual, operation_id="wrong"))
                elif failure == "epoch":
                    settlement = replace(settlement, dual=replace(
                        settlement.dual, process_epoch="other"))
                elif failure == "stale":
                    settlement = replace(settlement, request_started_elapsed_s=1.,
                        dual=replace(settlement.dual, request_started_s=1.))
                elif failure == "duplicate":
                    settlement = replace(settlement, dual=replace(
                        settlement.dual, bw_reference=settlement.dual.rd_reference))
                elif failure == "late":
                    settlement = replace(settlement, dual=replace(
                        settlement.dual, observed_upper_s=11.))
                rev, stopped = await settle_budget(identity, revision, settlement)
                self.assertEqual(rev, 2)
                self.assertIsNotNone(stopped.invalid_reason)
                self.assertEqual((await read_budget(identity)), (rev, stopped))
                with self.assertRaises(ValueError):
                    await reserve_budget(identity, rev, proposal(recipe, 3, 20.))

    async def test_concurrent_duplicate_reservation_one_winner(self):
        recipe, ledger = fixture()
        identity = ledger.plan.identity
        await create_budget(ledger)
        first = proposal(recipe, 1, 0.)
        candidates = await asyncio.gather(
            reserve_budget(identity, 0, first),
            reserve_budget(identity, 0, first),
            return_exceptions=True,
        )
        self.assertEqual(sum(isinstance(x, tuple) for x in candidates), 1)
        revision, state = await read_budget(identity)
        self.assertEqual(revision, 1)
        self.assertEqual(state.pending, first)
