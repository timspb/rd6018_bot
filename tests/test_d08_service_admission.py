"""Actual isolated registry -> preflight -> serialized START review boundary."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock

import database
from battery_registry import init_battery_registry, upsert_battery, record_service_review, latest_service_review
from pb_domain import BatteryIdentity, BatteryChemistry, BatteryCondition, BatteryLifecycle, ChargeIntent
from runtime.charge.evidence.service_assessment import FunctionalAssessment, ServiceReviewEvidence, RecoveryReview
from application.start_service_review import review_automatic_start
from application.start_preflight import StartPreflightService
from application.start_request import StartRequest
from application.start_transaction_service import start_profile_transactional_result
from runtime.safety.output_policy import EnableResult
from runtime.ui.telegram.battery_selection import parse_service_review
from tests.test_start_transaction_service import FakeApp, FakeMessage
from tests.test_start_preflight import _App


class AdmissionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.root = tempfile.TemporaryDirectory()
        self.old_path = database.DB_PATH
        database.DB_PATH = str(Path(self.root.name)/"test.db")
        self.session_path = Path(self.root.name)/"charge_session.json"
        await init_battery_registry()
        self.identity = BatteryIdentity("efb-70", BatteryChemistry.EFB, 70., "synthetic", "test")
        await upsert_battery(self.identity, BatteryLifecycle(), updated_at=100.)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH = self.old_path
        self.root.cleanup()

    @staticmethod
    def evidence(**changes):
        args = dict(function=FunctionalAssessment.INSUFFICIENT, history_kind="ordinary_charge",
                    dangerous_defect=False, function_reference="synthetic load under defined conditions",
                    history_reference="synthetic completed ordinary profile",
                    method_reference="synthetic reviewed method", domain_reference="synthetic reviewed domain",
                    defect_reference="synthetic inspection")
        args.update(changes)
        return ServiceReviewEvidence(**args)

    async def save(self, *, evidence=None, intent=ChargeIntent.RECOVERY, scope="default"):
        return await record_service_review("efb-70", intent=intent, recipe_scope=scope,
                                           evidence=evidence or self.evidence(), reviewed_at=200.)

    async def review(self, **changes):
        args = dict(profile="EFB", capacity_ah=70., battery_id="efb-70",
                    intent=ChargeIntent.RECOVERY, condition=BatteryCondition.UNKNOWN, scope="default")
        args.update(changes)
        return await review_automatic_start(**args)

    def request(self, **changes):
        args = dict(profile="EFB",capacity_ah=70., battery_identity=self.identity,
                    battery_id="efb-70", operator="synthetic", intent=ChargeIntent.RECOVERY)
        args.update(changes)
        return StartRequest(**args)

    async def test_unknown_denied_and_history_not_suspected_condition(self):
        self.assertEqual((await self.review()).status, RecoveryReview.REVIEW_REQUIRED)
        await self.save(evidence=self.evidence(history_kind="unknown"))
        self.assertEqual((await self.review()).status, RecoveryReview.REVIEW_REQUIRED)
        await self.save(evidence=self.evidence(domain_reference=""))
        self.assertEqual((await self.review()).status, RecoveryReview.REVIEW_REQUIRED)
        await self.save(evidence=self.evidence(dangerous_defect=None))
        self.assertEqual((await self.review()).status, RecoveryReview.REVIEW_REQUIRED)

    async def test_both_admissible_histories_and_scope(self):
        for history in ("ordinary_charge", "confirmed_loss"):
            row = await self.save(evidence=self.evidence(history_kind=history))
            review = await self.review()
            self.assertTrue(review.allowed)
            self.assertEqual(review.review_id,row)
            self.assertEqual(review.battery_identity,self.identity)
        for change in (dict(profile="AGM"), dict(capacity_ah=71.), dict(battery_id="other"),
                       dict(condition=BatteryCondition.HEALTHY), dict(intent=ChargeIntent.CONDITIONING),
                       dict(scope="native:other:1")):
            with self.subTest(change=change):
                self.assertFalse((await self.review(**change)).allowed)
        await self.save(scope="native:test:2")
        self.assertFalse((await self.review()).allowed)
        self.assertTrue((await self.review(scope="native:test:2")).allowed)
        self.assertFalse((await self.review(scope="native:test:3")).allowed)

    async def test_latest_incomplete_or_defect_overrides_and_refill_invalidates(self):
        await self.save()
        await self.save(evidence=self.evidence(function=FunctionalAssessment.ADEQUATE))
        self.assertEqual((await self.review()).status, RecoveryReview.NO_NEED)
        await self.save(evidence=self.evidence(dangerous_defect=True))
        self.assertEqual((await self.review()).status, RecoveryReview.SAFETY_STOP)
        await self.save()
        await upsert_battery(self.identity, BatteryLifecycle(), updated_at=201.)
        self.assertFalse((await self.review()).allowed)
        self.assertFalse((await latest_service_review("efb-70")).current)

    async def test_normal_and_diagnostic_independent_from_review_store(self):
        with patch("battery_registry.latest_service_review", new_callable=AsyncMock,
                   side_effect=AssertionError("unneeded lookup")) as lookup:
            for intent in (ChargeIntent.NORMAL,ChargeIntent.DIAGNOSTIC):
                self.assertTrue((await self.review(intent=intent)).allowed)
            lookup.assert_not_awaited()

    async def test_actual_preflight_and_final_owner_recheck(self):
        service=StartPreflightService(_App())
        self.assertFalse((await service.evaluate(self.request())).allowed)
        review_id=await self.save()
        result=await service.evaluate(self.request())
        self.assertTrue(result.allowed,result.reasons)
        self.assertEqual(result.battery_identity,self.identity)
        # A newer unknown assessment after preview invalidates the actual START.
        await self.save(evidence=self.evidence(function=FunctionalAssessment.UNKNOWN))
        app=FakeApp(EnableResult(enabled=True))
        app.session_path=self.session_path
        pending=SimpleNamespace(profile="EFB",capacity_ah=70.,intent=ChargeIntent.RECOVERY,
                                battery_id="efb-70",condition=BatteryCondition.UNKNOWN)
        with patch("application.start_transaction_service.get_or_create_execution_port",
                   side_effect=lambda a:a.execution_port), patch(
                   "runtime.charge.persistence.SESSION_FILE",str(self.session_path)):
            outcome=await start_profile_transactional_result(app,FakeMessage(),pending)
            self.assertFalse(outcome.started)
            self.assertEqual(outcome.persistence_status.value,"NOT_ATTEMPTED")
            self.assertFalse(app.charge_controller.started)
            self.assertIsNone(app.hass.enable_kwargs)
            self.assertFalse(self.session_path.exists())
            review_id=await self.save()
            outcome=await start_profile_transactional_result(app,FakeMessage(),pending)
        self.assertTrue(outcome.started,outcome.reason)
        self.assertIn(f"service_review_id={review_id}",app.events[-1][-1])
        import json
        from runtime.charge.evidence.service_assessment import read_session_service_review, SERVICE_REVIEW_KEY
        document=json.loads(self.session_path.read_text(encoding="utf-8"))
        binding=read_session_service_review(document)
        self.assertEqual(binding.review_id,review_id)
        self.assertEqual(binding.battery_id,"efb-70")
        self.assertEqual(binding.scope,"default")
        self.assertEqual(binding,app.charge_controller._service_review_binding)
        from runtime.charge.session_atomic import complete_session_document
        self.assertEqual(complete_session_document(app.charge_controller,document,
            previous=document,now_s=1001.)[SERVICE_REVIEW_KEY],binding.document())
        app.charge_controller._service_review_binding=None
        with self.assertRaisesRegex(ValueError,"binding lost"):
            complete_session_document(app.charge_controller,document,previous=document,now_s=1001.)


    async def test_real_review_superseded_after_start_pending_denies_first_on(self):
        from application.start_service_review import revalidate_bound_service_review
        original_review=await self.save()
        app=FakeApp(EnableResult(enabled=True))
        app.session_path=self.session_path
        pending=SimpleNamespace(profile="EFB",capacity_ah=70.,
            intent=ChargeIntent.RECOVERY,battery_id="efb-70",
            condition=BatteryCondition.UNKNOWN)
        seen=[]
        async def change_review_at_last_boundary(host):
            seen.append((host._service_review_binding.review_id,
                         self.session_path.exists()))
            # Current review changes AFTER the first START check and after
            # START_PENDING is saved, but BEFORE the physical Output ON.
            newer=await self.save(evidence=self.evidence(
                function=FunctionalAssessment.UNKNOWN))
            self.assertGreater(newer,original_review)
            return await revalidate_bound_service_review(host)
        with patch("application.start_transaction_service.get_or_create_execution_port",
                   side_effect=lambda a:a.execution_port),patch(
                   "runtime.charge.persistence.SESSION_FILE",str(self.session_path)),patch(
                   "application.start_service_review.revalidate_bound_service_review",
                   side_effect=change_review_at_last_boundary):
            outcome=await start_profile_transactional_result(app,FakeMessage(),pending)
        self.assertFalse(outcome.started)
        self.assertEqual(outcome.persistence_status.value,"ROLLED_BACK")
        self.assertEqual(seen,[(original_review,True)])
        self.assertIsNone(app.hass.enable_kwargs)
        self.assertEqual(app.execution_port.off_calls,0)
        self.assertFalse(app.execution_port.session_recovery_guard.quarantined)
        self.assertFalse(self.session_path.exists())
        self.assertEqual((await latest_service_review("efb-70")).review_id,
                         original_review+1)

    async def test_numeric_domain_is_versioned_and_never_silently_ignored(self):
        from runtime.charge.strategy.desulfation import DesulfationResearchDomain
        from dataclasses import replace
        # Synthetic test values only; no calibrated battery recommendation.
        domain=DesulfationResearchDomain("synthetic reviewed domain",15.,1.,60.,.1,1.5)
        evidence=self.evidence(desulfation_domain=domain)
        with self.assertRaisesRegex(ValueError,"explicit recipe version"):
            await self.save(evidence=evidence)
        for scope in ("native:test:0","step:test:01","native::1"):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                await self.save(evidence=evidence,scope=scope)
        with self.assertRaisesRegex(ValueError,"reviewed domain evidence"):
            self.evidence(desulfation_domain=replace(domain,evidence_reference="different reference"))
        review_id=await self.save(evidence=evidence,scope="native:test:2")
        await database.close_db()
        stored=await latest_service_review("efb-70")
        self.assertEqual(stored.review_id,review_id)
        self.assertEqual(stored.evidence.desulfation_domain,domain)
        review=await self.review(scope="native:test:2")
        self.assertEqual(review.desulfation_domain,domain)
        self.assertFalse(review.allowed)
        self.assertEqual(review.detail,"numeric_domain_budget_not_executable")
        for scope in ("default","native:test:3","step:test:2"):
            self.assertEqual((await self.review(scope=scope)).detail,"review_context_changed")
        for field in ("max_voltage_v","max_current_a"):
            await self.save(evidence=self.evidence(desulfation_domain=replace(domain,**{field:99.})),
                            scope="native:test:2")
            review=await self.review(scope="native:test:2")
            self.assertFalse(review.allowed)
            self.assertEqual(review.detail,"numeric_domain_outside_existing_envelope")
        await self.save(evidence=evidence,scope="native:test:2")
        await upsert_battery(self.identity,BatteryLifecycle(),updated_at=300.)
        self.assertEqual((await self.review(scope="native:test:2")).detail,"review_context_changed")

    async def test_numeric_review_is_not_a_legacy_default_start(self):
        from runtime.charge.strategy.desulfation import DesulfationResearchDomain
        domain=DesulfationResearchDomain("synthetic reviewed domain",15.,1.,60.,.1,1.5)
        await self.save(evidence=self.evidence(desulfation_domain=domain),scope="native:test:2")
        service=StartPreflightService(_App())
        result=await service.evaluate(self.request(context={"native_recipe_name":"test","native_recipe_version":2}))
        self.assertFalse(result.allowed)
        self.assertIn("numeric_domain_budget_not_executable"," ".join(result.reasons))
        app=FakeApp(EnableResult(enabled=True))
        app.session_path=self.session_path
        pending=SimpleNamespace(profile="EFB",capacity_ah=70.,intent=ChargeIntent.RECOVERY,
                                battery_id="efb-70",condition=BatteryCondition.UNKNOWN)
        with patch("application.start_transaction_service.get_or_create_execution_port",
                   side_effect=lambda a:a.execution_port), patch(
                   "runtime.charge.persistence.SESSION_FILE",str(self.session_path)):
            outcome=await start_profile_transactional_result(app,FakeMessage(),pending)
        self.assertFalse(outcome.started)
        self.assertEqual(outcome.persistence_status.value,"NOT_ATTEMPTED")
        self.assertIsNone(app.hass.enable_kwargs)
        self.assertFalse(self.session_path.exists())
        # Resolve the actual saved pinned native recipe, not just the default
        # scope mismatch. The review is current but its budget is not executable.
        from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
        from runtime.charge.programs.recipe_catalog import RecipeCatalog
        from runtime.charge.programs.recipe_library import RecipeLibrary
        root=Path(self.root.name)
        app._user_recipe_catalog=RecipeCatalog(RecipeLibrary(
            root/"user_recipes",max_voltage_v=15.5,max_current_a=7.2))
        library=NativeRecipeDraftLibrary(root/"native_recipe_drafts")
        for version in (1,2):
            library.save("test",version,{
                "schema":1,"base_recipe_id":"native_efb_recovery",
                "execution_kind":"native_authority","overrides":{},
            })
        pending.native_recipe_name="test"
        pending.native_recipe_version=2
        with patch("application.start_transaction_service.get_or_create_execution_port",
                   side_effect=lambda a:a.execution_port), patch(
                   "runtime.charge.persistence.SESSION_FILE",str(self.session_path)):
            outcome=await start_profile_transactional_result(app,FakeMessage(),pending)
        self.assertFalse(outcome.started)
        self.assertIn("numeric_domain_budget_not_executable",outcome.reason)
        self.assertEqual(outcome.persistence_status.value,"NOT_ATTEMPTED")
        self.assertIsNone(app.hass.enable_kwargs)
        self.assertFalse(self.session_path.exists())

    def test_parse_numeric_domain_with_explicit_revision(self):
        base="efb-70 | recovery | native:test:2 | insufficient | confirmed_loss | clear | load | history | method | domain | inspection"
        _,_,_,evidence=parse_service_review(base+" | 15 1 60 0,1 1.5")
        self.assertEqual(evidence.desulfation_domain.max_ah,.1)
        self.assertEqual(evidence.desulfation_domain.evidence_reference,"domain")
        for command in (base+" | 15 1 60 0 1.5",base+" | 15 1 nan 0.1 1.5",
                        base+" | 15 1 60",base.replace("native:test:2","default")+" | 15 1 60 .1 1.5"):
            with self.subTest(command=command), self.assertRaises(ValueError):
                parse_service_review(command)

    async def test_review_missing_store_denies_instead_of_implicit_admission(self):
        with patch("battery_registry.latest_service_review",new_callable=AsyncMock,side_effect=OSError("synthetic")):
            self.assertEqual((await self.review()).status,RecoveryReview.REVIEW_REQUIRED)

    def test_operator_input_not_a_single_boolean(self):
        ident,intent,scope,evidence=parse_service_review(
            "efb-70 | recovery | default | insufficient | confirmed_loss | clear | load | history | method | domain | inspection")
        self.assertEqual(ident,"efb-70")
        self.assertEqual(intent,ChargeIntent.RECOVERY)
        self.assertEqual(scope,"default")
        self.assertEqual(evidence.assess(self.identity,intent),RecoveryReview.CANDIDATE_REVIEWED)
        with self.assertRaises(ValueError):
            parse_service_review("efb-70 | recovery | default | insufficient | confirmed_loss | clear | | history | method | domain | inspection")
        with self.assertRaises(ValueError):
            parse_service_review("efb-70 | recovery | step:test:0 | insufficient | confirmed_loss | clear | load | history | method | domain | inspection")

    async def test_bound_review_resume_uses_exact_original_review(self):
        from application.start_service_review import revalidate_bound_service_review
        from runtime.charge.evidence.service_assessment import SessionServiceReview
        from tests.test_session_recovery_cycle import FakeController, SessionRecoveryCycleTests, observation
        rid=await self.save()
        controller=FakeController("MAIN",unavailable=True)
        controller._v2_trace_session_id="test-session"
        controller._v2_battery_id="efb-70"
        controller._v2_intent=ChargeIntent.RECOVERY
        controller._v2_condition_before=BatteryCondition.UNKNOWN
        controller.battery_type="EFB"
        controller.ah_capacity=70
        controller._service_review_binding=SessionServiceReview(
            rid,"test-session","efb-70","recovery","default")
        self.assertIsNone(await revalidate_bound_service_review(controller))
        # Same facts but a new review is not the original START review.
        await self.save()
        self.assertIn("superseded",await revalidate_bound_service_review(controller))
        for observed in (observation(),observation(output_on=True,current=1.)):
            result,port,_=await SessionRecoveryCycleTests()._run(controller,observed)
            self.assertEqual(port.calls,[("off",)])
            self.assertTrue(port.session_recovery_guard.quarantined)
            self.assertFalse(result.output_on)
        await self.save(evidence=self.evidence(dangerous_defect=True))
        self.assertIn("SAFETY_STOP",await revalidate_bound_service_review(controller))
        # Operator pause retains its existing OFF containment, even for steps.
        from tests.test_modularization_operator_pause_use_case import Host
        from application.operator_pause_use_case import toggle_operator_pause
        h=Host(output="on",paused=100.)
        h.charge_controller._service_review_binding=controller._service_review_binding
        h.charge_controller._step_recipe_session_identity=object()
        await toggle_operator_pause(h)
        self.assertEqual(h.port.events,["off"])
        self.assertEqual(h.clears,0)
        self.assertTrue(h._operator_pause_active())
