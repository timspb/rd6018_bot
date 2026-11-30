"""D12.10/P09 RD-only adaptive DESULF: pure decision to real port boundary.

No hardware, no physical output. Synthetic Native mode/readback in a fake
existing execution owner; confirms one-way Iset reduction, not sulfate removal.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from application.execution_port import ExecutionPort
from application.guard_execution_owner_lock import GuardExecutionOwnerLock
from runtime.charge.strategy.desulf_workpoint import (
    decide_lower_current, WorkpointAction,
)
from tests.test_main_guard_transaction import FakeOwner
from runtime.charge.programs.native_recipe_draft import validate_native_draft
from runtime.charge.programs.native_recipe_session import require_supported_native_execution


PIN = {
    "charge.desulfation.base_voltage_v": 16.3,
    "charge.desulfation.current_c_rate": 0.02,
    "charge.desulfation.cc_boundary_v": 15.0,
    "charge.desulfation.lower_current_c_rate": 0.01,
}
PARAMS = {
    "base_voltage_v": 16.3, "current_c_rate": .02,
    "cc_boundary_v": 15.0, "lower_current_c_rate": .01,
}
SEGMENT = ("session", 1000., 1, 1010.)


def native_exposure(*, voltage=15.1, upper=16.3, current_i=1.44,
                    actual_i=1.44, mode=1, output=1,
                    valid=True, interrupted=False):
    from tests.test_d08_exposure_trace import sample
    from copy import deepcopy
    report = deepcopy(sample(100, i=actual_i, p=15.1*actual_i,
                             output=output, segment=SEGMENT,
                             interrupted=interrupted))
    fields = report["fields"]
    fields["voltage"]["value"] = voltage
    fields["set_voltage_readback_v2"]["value"] = upper
    fields["set_current_readback_v2"]["value"] = current_i
    fields["regulation_code"]["value"] = mode
    report["valid"] = valid
    return report


def decide(**changes):
    args = dict(
        exposure=native_exposure(), pinned_parameters=PARAMS,
        capacity_ah=72., original_current_a=1.44,
        profile="EFB", intent="recovery",
        current_stage="DESULFATION",
    )
    args.update(changes)
    return decide_lower_current(**args)


class P09PinnedPolicyTests(unittest.TestCase):
    def test_positive_reduction_is_exactly_one_pinned_lower_current(self):
        decision = decide()
        self.assertIs(decision.action, WorkpointAction.LOWER_CURRENT)
        self.assertAlmostEqual(decision.current_a, .72)
        self.assertFalse(decision.metadata()["actuator_authority"])
        self.assertEqual(decision.metadata()["observed_function"],"UNKNOWN")

    def test_no_auto_voltage_or_unreviewed_alternative(self):
        for bad in (
            dict(pinned_parameters={}),
            dict(pinned_parameters={"lower_current_c_rate": .01}),
            dict(profile="AGM"),
            dict(intent="normal"),
            dict(exposure=native_exposure(mode=0)),
            dict(exposure=native_exposure(voltage=14.9)),
            dict(exposure=native_exposure(valid=False)),
            dict(exposure=native_exposure(interrupted=True)),
            dict(exposure=native_exposure(current_i=.72)),
        ):
            with self.subTest(bad=bad):
                self.assertIsNot(decide(**bad).action, WorkpointAction.LOWER_CURRENT)

    def test_p08_interrupted_but_fresh_window_observes_without_adaptation(self):
        # A known transition is not evidence for a new current workpoint.
        # It is distinct from missing/stale mandatory Native evidence.
        transition = decide(exposure=native_exposure(interrupted=True))
        self.assertIs(transition.action, WorkpointAction.HOLD)
        self.assertEqual(transition.reason, "p08_transition_observe_no_adaptation")
        for bad in (native_exposure(valid=False),
                    {**native_exposure(interrupted=True), "native_fresh": False},
                    None):
            with self.subTest(bad=bad):
                self.assertEqual(decide(exposure=bad).reason,
                                 "p09_native_window_unqualified")

    def test_pinned_native_recipe_rejects_upward_or_partial_options(self):
        def draft(overrides,recipe_id="native_efb_recovery"):
            return validate_native_draft({
                "schema":1, "execution_kind":"native_authority",
                "base_recipe_id":recipe_id, "overrides":overrides,
            })
        good = draft(PIN)
        require_supported_native_execution(good)
        for change in (
            {"charge.desulfation.lower_current_c_rate":.03},
            {"charge.desulfation.cc_boundary_v":17.0},
        ):
            with self.subTest(change=change),self.assertRaises(ValueError):
                require_supported_native_execution(draft(PIN|change))
        for missing in ("charge.desulfation.current_c_rate",
                        "charge.desulfation.base_voltage_v"):
            with self.subTest(missing=missing),self.assertRaises(ValueError):
                require_supported_native_execution(draft({k:v for k,v in PIN.items() if k!=missing}))
        with self.assertRaises(ValueError):
            draft(PIN,"native_agm_recovery")


    def test_zero_defaults_from_native_editor_remain_fully_inactive(self):
        # The existing editor saves one field at a time. A zero optional
        # default is a draft-only/inactive value, not an incomplete physical
        # workpoint or a reason to stop a legacy recovery program.
        from runtime.charge.programs.native_recipe_parameters import native_recipe_parameters
        params={s.key:s.default for s in native_recipe_parameters("native_efb_recovery")
                if s.key in {"charge.desulfation.cc_boundary_v",
                             "charge.desulfation.lower_current_c_rate"}}
        self.assertEqual(set(params),set([
            "charge.desulfation.cc_boundary_v",
            "charge.desulfation.lower_current_c_rate",
        ]))
        self.assertEqual(list(params.values()),[0.,0.])
        self.assertIs(decide(pinned_parameters=dict(
            cc_boundary_v=0.,lower_current_c_rate=0.)).action,
            WorkpointAction.HOLD)
        # A single zero-setting is an executable old recipe, with P09 inert;
        # any positive incomplete setting remains unstartable.
        from runtime.charge.programs.native_recipe_catalog import get_native_recipe
        from runtime.charge.programs.native_recipe_draft import validate_native_draft
        from runtime.charge.programs.native_recipe_session import require_supported_native_execution
        for spec in params:
            item=validate_native_draft({
                "schema":1,"execution_kind":"native_authority",
                "base_recipe_id":"native_efb_recovery",
                "overrides":{spec:0.},
            })
            require_supported_native_execution(item)

class P09RestartContainmentTests(unittest.TestCase):
    def test_pinned_active_desulf_cannot_auto_restore_unpersisted_workpoint(self):
        import json
        import tempfile
        from pathlib import Path
        from runtime.charge.session_restore import restore_session
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session.json"
            path.write_text(json.dumps({
                "stage": "DESULFATION", "profile": "EFB",
                "v2_intent": "recovery", "saved_at": 1,
            }), encoding="utf-8")
            host = SimpleNamespace(STAGE_DESULFATION="DESULFATION")
            selection = SimpleNamespace(overrides=tuple(PIN.items()))
            with patch("runtime.charge.programs.native_recipe_session.restore_native_selection",
                       return_value=selection):
                restored, reason = restore_session(
                    host, 15.0, 1.0, 0.0, session_file=str(path))
            self.assertFalse(restored)
            self.assertIn("Native reconciliation", reason)
            self.assertFalse(hasattr(host, "current_stage"))
            self.assertTrue(path.exists())


class P08ActualStageOwnerTests(unittest.TestCase):
    def test_valid_interruption_observes_but_missing_native_stops(self):
        from runtime.charge.runtime.recovery_scaffold import apply_desulfation_authority_tick
        from runtime.charge.evidence.service_assessment import SessionServiceReview
        from runtime.charge.decisions import AuthorityAction
        from pb_domain import ChargeIntent
        host = SimpleNamespace(
            stage_start_time=1000., battery_type="EFB", ah_capacity=72.,
            _v2_intent=ChargeIntent.RECOVERY,
            _v2_trace_session_id="session", _v2_battery_id="battery",
            _service_review_binding=SessionServiceReview(
                1, "session", "battery", "recovery", "native:reviewed:1"),
            _native_recipe_session_selection=SimpleNamespace(name="reviewed", version=1),
            _desulf_target=lambda temperature:(16.3, 1.44),
            STAGE_DESULFATION="Desulfation",
        )
        with patch("runtime.charge.programs.native_recipe_session.native_target_parameters",
                   return_value=PARAMS), patch(
                   "runtime.charge.runtime.stop_diagnose.apply_stop_and_diagnose") as stop:
            actions = {}
            verdict = apply_desulfation_authority_tick(
                host, timestamp_s=1100., voltage=15.1, current=1.44,
                temp=25., ah=1., actions=actions,
                exposure=native_exposure(interrupted=True))
            self.assertIs(verdict.action, AuthorityAction.CONTINUE)
            self.assertEqual(actions["desulf_workpoint"]["reason"],
                             "p08_transition_observe_no_adaptation")
            self.assertNotIn("set_current", actions)
            self.assertNotIn("set_voltage", actions)
            self.assertNotIn("turn_off", actions)
            stop.assert_not_called()
            actions = {}
            verdict = apply_desulfation_authority_tick(
                host, timestamp_s=1100., voltage=15.1, current=1.44,
                temp=25., ah=1., actions=actions,
                exposure=native_exposure(valid=False))
            self.assertIs(verdict.action, AuthorityAction.STOP_AND_DIAGNOSE)
            self.assertEqual(verdict.reason, "desulfation_adaptive_evidence_invalid")
            stop.assert_called_once()


class P09PhysicalPortIntegration(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.owner=FakeOwner()
        self.owner.live["set_current_readback_v2"]=1.44
        self.owner.live["current"]=1.44
        for meta in self.owner.live["_meta"].values():
            meta["connection_generation"] = 7
        self.owner.live["_meta"]["set_current_readback_v2"].update(
            source_key="configured_current", device_id=0, key=18)
        from pb_domain import ChargeIntent
        from runtime.charge.evidence.service_assessment import SessionServiceReview
        from runtime.charge.programs.native_recipe_session import (
            NativeRecipeSessionSelection, _digest,
        )
        payload = {"name": "reviewed", "version": 1,
                   "base_recipe_id": "native_efb_recovery",
                   "overrides": PIN}
        selection = NativeRecipeSessionSelection(
            name="reviewed", version=1,
            base_recipe_id="native_efb_recovery", profile="EFB",
            intent="recovery", overrides=tuple(sorted(PIN.items())),
            content_sha256=_digest(payload))
        self.controller=SimpleNamespace(
            current_stage="Desulfation", _v2_trace_session_id="session",
            _v2_battery_id="battery", battery_type="EFB", ah_capacity=72.,
            _v2_intent=ChargeIntent.RECOVERY,
            _native_recipe_session_selection=selection,
            _service_review_binding=SessionServiceReview(
                1, "session", "battery", "recovery", "native:reviewed:1"),
        )
        from unittest.mock import AsyncMock
        validator = patch(
            "application.start_service_review.revalidate_bound_service_review",
            new=AsyncMock(return_value=None))
        validator.start()
        self.addCleanup(validator.stop)
        # The physical owner also reads the CURRENT immutable registry row.
        # P09's original lower-current test supplies a reviewed *ordinary*
        # domain; no experiment is granted and no new DB is touched.
        from dataclasses import replace
        from tests.test_d08_p11_review_source import P11ReviewedSourceTests
        review_fixture=P11ReviewedSourceTests()
        review_fixture.setUp()
        ordinary=review_fixture.record
        ordinary.evidence=replace(ordinary.evidence,
            desulfation_domain=None,reviewed_budget=None,
            p11_diagnostic_off_reference="")
        ordinary.review_id=1
        current_review=patch("battery_registry.latest_service_review",
                             new=AsyncMock(return_value=ordinary))
        current_review.start()
        self.addCleanup(current_review.stop)
        self.app=SimpleNamespace(charge_controller=self.controller)
        self.port=ExecutionPort(self.owner,app=self.app)
        self.port.bind_guard_owner_lock(GuardExecutionOwnerLock())
        self.actions={
            "set_current":.72,
            "desulf_verified_current_reduction":{
                "session_id":"session", "battery_id":"battery",
                "stage":"Desulfation", "target_current_a":.72,
                "original_current_a":1.44,
                "recipe_scope":"native:reviewed:1",
            },
        }
        self.original_set=self.owner.set_current

        async def fresh_set(value):
            ok=await self.original_set(value)
            if self.owner.mirror:
                self.owner.live["current"] = min(self.owner.live["current"], value)
            self.owner.live["_meta"]["set_current_readback_v2"]["subscription_timestamp_monotonic"]+=1
            return ok

        self.owner.set_current=fresh_set

    async def execute(self,actions=None):
        return await self.port.execute_controller_actions(
            self.actions if actions is None else actions, self.owner.live,
            max_stage_current_a=5.0, recipe_voltage_ceiling_v=16.5)

    async def test_one_physically_programmed_current_and_fresh_ack(self):
        result=await self.execute()
        self.assertTrue(result.desulf_current_verified)
        self.assertFalse(result.final_verification_failed)
        self.assertEqual(self.owner.events,[("set_current",.72)])
        self.assertEqual(self.owner.live["set_current_readback_v2"],.72)

    async def test_wrong_identity_denies_setter_and_requests_off(self):
        wrong=dict(self.actions)
        wrong["desulf_verified_current_reduction"]={
            **self.actions["desulf_verified_current_reduction"],"session_id":"old"}
        result=await self.execute(wrong)
        self.assertFalse(result.desulf_current_verified)
        self.assertFalse(result.desulf_current_off_confirmed)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.owner.events,[("OFF",)])

    async def test_unverified_postwrite_ack_requests_physical_off(self):
        from application import desulf_verified_reduction as boundary
        self.owner.mirror=False
        with patch.object(boundary,"POSTWRITE_CONVERGENCE_S",0.0):
            result=await self.execute()
        self.assertFalse(result.desulf_current_verified)
        self.assertFalse(result.desulf_current_off_confirmed)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.owner.events,[("set_current",.72),("OFF",)])


    async def test_stale_review_cannot_program_even_reducing_workpoint(self):
        from unittest.mock import AsyncMock
        with patch("application.start_service_review.revalidate_bound_service_review",
                   new=AsyncMock(return_value="service_review_superseded")):
            result=await self.execute()
        self.assertFalse(result.desulf_current_verified)
        self.assertFalse(result.desulf_current_off_confirmed)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.owner.events,[("OFF",)])

    async def test_lost_owner_lock_denies_current_write_and_requests_off(self):
        # A stand-alone/parallel executor cannot claim the app's lock.
        self.port._guard_owner_lock=None
        result=await self.execute()
        self.assertFalse(result.desulf_current_verified)
        self.assertFalse(result.desulf_current_off_confirmed)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.owner.events,[("OFF",)])

    async def test_cancelled_inflight_setter_still_attempts_off(self):
        entered=asyncio.Event()
        async def blocked_current(value):
            self.owner.events.append(("set_current",round(value,3)))
            entered.set()
            await asyncio.Event().wait()
        self.owner.set_current=blocked_current
        task=asyncio.create_task(self.execute())
        await asyncio.wait_for(entered.wait(),timeout=1.)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(task,timeout=1.)
        self.assertEqual(self.owner.events,[("set_current",.72),("OFF",)])
        self.assertEqual(self.owner.live["output_state_code_v2"],0)

    async def test_unbound_native_selection_never_sends_current(self):
        self.controller._native_recipe_session_selection=None
        result=await self.execute()
        self.assertFalse(result.desulf_current_verified)
        self.assertFalse(result.desulf_current_off_confirmed)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.owner.events,[("OFF",)])



    async def test_fresh_post_off_native_evidence_is_the_only_off_proof(self):
        """A second RD output callback, not OFF ACK, settles containment."""
        import time
        async def post_off_native():
            await asyncio.sleep(.002)
            return 0, {
                "source":"esp_native_api", "status":"ok",
                "native_type":"SensorState", "age_s":.001,
                "connection_generation":7,
                "subscription_timestamp_monotonic":time.monotonic(),
            }
        self.owner.get_native_physical_output_report=post_off_native
        self.owner.mirror=False
        from application import desulf_verified_reduction as boundary
        with patch.object(boundary,"POSTWRITE_CONVERGENCE_S",0.0):
            result=await self.execute()
        self.assertFalse(result.desulf_current_verified)
        self.assertTrue(result.desulf_current_off_confirmed)
        self.assertFalse(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.owner.events,
                         [("set_current",.72),("OFF",),("OFF",)])

    async def test_wrong_native_iset_source_cannot_satisfy_ack(self):
        self.owner.live["_meta"]["set_current_readback_v2"]["source_key"]="set_current_fake"
        result=await self.execute()
        self.assertFalse(result.desulf_current_verified)
        self.assertFalse(result.desulf_current_off_confirmed)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.owner.events,[("OFF",)])

    async def test_native_iset_ack_without_actual_current_containment_is_not_success(self):
        # A fresh Iset register alone cannot prove the current physically
        # dropped; stale or contradictory actual-I must be contained.
        from application import desulf_verified_reduction as boundary
        async def programming_without_actual_current_drop(value):
            ok = await self.original_set(value)
            self.owner.live["_meta"]["set_current_readback_v2"]["subscription_timestamp_monotonic"] += 1
            return ok
        self.owner.set_current = programming_without_actual_current_drop
        with patch.object(boundary, "POSTWRITE_CONVERGENCE_S", 0.0):
            result = await self.execute()
        self.assertFalse(result.desulf_current_verified)
        self.assertFalse(result.desulf_current_off_confirmed)
        self.assertTrue(self.port.session_recovery_guard.quarantined)
        self.assertEqual(self.owner.events,[("set_current",.72),("OFF",)])
        self.assertEqual(self.owner.live["output_state_code_v2"],0)


class P09ExistingDesulfStageIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        import database
        await database.close_db()

    async def test_original_desulf_owner_proposes_only_pinned_lower_current(self):
        from tests.test_desulfation_ownership_cutover import (
            DesulfationOwnershipCutoverTests, FixedRuntime, analysis_at,
        )
        from tests.test_d08_main_native_evidence import live
        from tests.test_d08_exposure_trace import add_exposure_fields
        from application.charge_session_tick import run_charge_session_tick
        from runtime.charge.evidence.service_assessment import SessionServiceReview
        from runtime.charge.programs.native_recipe_session import (
            NativeRecipeSessionSelection, _digest,
        )
        from pb_domain import ChargeIntent

        original = DesulfationOwnershipCutoverTests(
            "test_imin_or_delta_evidence_cannot_finish_intermediate_recovery")
        host = original._controller(profile="EFB", capacity=72, now=10000.)
        host._v2_battery_id = "battery"
        host._v2_trace_session_id = "session"
        data = {
            "name":"reviewed","version":1,"base_recipe_id":"native_efb_recovery",
            "overrides":PIN,
        }
        host._native_recipe_session_selection = NativeRecipeSessionSelection(
            name="reviewed",version=1,base_recipe_id="native_efb_recovery",
            profile="EFB",intent="recovery",
            overrides=tuple(sorted(PIN.items())),
            content_sha256=_digest(data))
        host._service_review_binding = SessionServiceReview(
            1, "session", "battery", "recovery", "native:reviewed:1")
        host._v2_intent = ChargeIntent.RECOVERY
        host._v2_runtime = FixedRuntime(
            analysis_at(10100.,voltage=15.1,current=1.44))
        raw = live(100.,current=1.44,iset=1.44,mode=1,output=1)
        raw["set_voltage_readback_v2"] = 16.3
        raw["battery_voltage"] = 15.1
        raw["switch"] = "on"
        add_exposure_fields(raw,power=21.744)
        raw["voltage"] = 15.1
        with patch("application.charge_session_tick.time.time",return_value=10100.), patch(
                "application.charge_session_tick.time.monotonic",return_value=101.):
            actions = await run_charge_session_tick(
                host, voltage=15.1,current=1.44,temp_ext=25.,
                is_cv=False,ah=12.,output_is_on=True,is_cc=True,native_live=raw)
        self.assertEqual(host.current_stage,host.STAGE_DESULFATION)
        self.assertNotIn("turn_on",actions)
        self.assertNotIn("set_voltage",actions)
        self.assertNotIn("turn_off",actions)
        self.assertAlmostEqual(actions["set_current"],.72)
        self.assertEqual(actions["desulf_workpoint"]["action"],"LOWER_CURRENT")
        self.assertEqual(actions["desulf_verified_current_reduction"]["session_id"],"session")
        self.assertEqual(actions["recovery_shadow"]["trace_point"]["recovery_exposure"]["native_fresh"],True)
        # The existing controller-action use case and single ExecutionPort
        # complete the SAME P09 proposal. Native Iset must advance in a new
        # callback before the controller commits the lower phase current.
        from application.controller_action_execution import execute_controller_action_batch
        from application.execution_port import ExecutionPort
        from application.guard_execution_owner_lock import GuardExecutionOwnerLock
        from tests.test_main_guard_transaction import FakeOwner
        from unittest.mock import AsyncMock
        import logging
        owner=FakeOwner()
        owner.live["set_current_readback_v2"]=1.44
        owner.live["current"]=1.44
        for meta in owner.live["_meta"].values():
            meta["connection_generation"]=7
        owner.live["_meta"]["set_current_readback_v2"].update(
            source_key="configured_current", device_id=0, key=18)
        original_set=owner.set_current
        async def new_native_callback(value):
            ok=await original_set(value)
            if owner.mirror:
                owner.live["current"] = min(owner.live["current"], value)
            owner.live["_meta"]["set_current_readback_v2"]["subscription_timestamp_monotonic"]+=1
            return ok
        owner.set_current=new_native_callback
        port=ExecutionPort(owner,app=SimpleNamespace(charge_controller=host))
        port.bind_guard_owner_lock(GuardExecutionOwnerLock())
        # The physical boundary now reads the actual immutable review.
        # Provide a normal reviewed P09 fixture, not a bypassed registry.
        from dataclasses import replace
        from tests.test_d08_p11_review_source import P11ReviewedSourceTests
        review_fixture=P11ReviewedSourceTests()
        review_fixture.setUp()
        ordinary=review_fixture.record
        ordinary.evidence=replace(ordinary.evidence,
            desulfation_domain=None,reviewed_budget=None,
            p11_diagnostic_off_reference="")
        ordinary.review_id=1
        with patch("application.start_service_review.revalidate_bound_service_review",
                   new=AsyncMock(return_value=None)), patch(
                   "battery_registry.latest_service_review",
                   new=AsyncMock(return_value=ordinary)):
            result=await execute_controller_action_batch(
                actions, owner.live, execution_port=port, controller=host,
                battery_v=15.1,current=1.44,temp=25.,ah=12.,
                max_stage_current_a=5.,recipe_voltage_ceiling_v=16.5,
                notify=lambda *a,**k:None,
                log_event=lambda *a,**k:None,
                logger=logging.getLogger("synthetic:p09"),
            )
        self.assertIsNone(result)
        self.assertEqual(owner.events,[("set_current",.72)])
        self.assertAlmostEqual(host._phase_current_limit,.72)
        after=decide(exposure=native_exposure(current_i=.72,actual_i=.72))
        self.assertIs(after.action,WorkpointAction.HOLD)
