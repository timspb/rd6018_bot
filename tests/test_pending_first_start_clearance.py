"""Exact first-START pending recovery through existing D084 operator clearance.

All effects are limited to a temporary directory; OFF evidence is a fake.
Never substitute this for physical Native confirmed OFF during live recovery.
"""
RD6018_TEST_TIER = "software"
RD6018_TEST_PLATFORM = "windows"

import asyncio
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from application.controller_session_retirement import _ControllerSessionRetirement
from application.operator_recovery_clearance import (
    OperatorRecoveryClearanceService, VerifiedOffEvidence
)
from application.guard_execution_owner_lock import GuardExecutionOwnerLock
from application.session_recovery_guard import SessionRecoveryGuard, RecoveryGuardState
from runtime.charge.persistence import begin_start_pending, StartPendingStatus
from runtime.journal.recovery_quarantine import RecoveryQuarantineJournal
from runtime.ui.telegram.recovery_clearance import TelegramRecoveryAuthority


class FirstStartPendingRecoveryTests(unittest.TestCase):
    def setup_pending(self, temp, *, reason="start_enable_off_receipt_invalid",
                      previous=False, mismatch=False):
        session = Path(temp) / "charge_session.json"
        quarantine = Path(temp) / "session_recovery_quarantine.json"
        sid, bid = "S-START", "B-CACA"
        candidate = {"v2_trace_session_id": sid, "v2_battery_id": bid,
                     "stage": "Main Charge", "target_voltage": 14.7,
                     "target_current": 7.2, "profile": "Ca/Ca"}
        if previous:
            session.write_text(json.dumps({"stage":"Idle","start_transaction_generation":0}))
        result = begin_start_pending(candidate, transaction_id="TX-EXACT", path=session)
        self.assertEqual(result.status, StartPendingStatus.COMMITTED)
        controller = SimpleNamespace(
            STAGE_IDLE="Idle", STAGE_MAIN="Main Charge",
            STAGE_MIX="Mix Charge", current_stage="Idle",
            _v2_trace_session_id=None, _v2_battery_id=None,
            _recovery_session_retirement_pending=True,
            _guarded_restore_candidate=None)
        # Seed journal identity as the original START owner did before cold boot.
        controller._v2_trace_session_id = "OTHER" if mismatch else sid
        controller._v2_battery_id = bid
        app=SimpleNamespace(charge_controller=controller)
        journal=RecoveryQuarantineJournal(quarantine,app)
        journal.persist(reason)
        controller._v2_trace_session_id=None
        controller._v2_battery_id=None
        guard=SessionRecoveryGuard(
            initial_state=RecoveryGuardState(True,reason), durable=True)
        class Port:
            def __init__(self):
                self.session_recovery_guard=guard
                self._guard_owner_lock=GuardExecutionOwnerLock()
                self.calls=0
                self.prove=True
            async def request_verified_off_evidence(self):
                self.calls+=1
                if not self.prove: return None
                return VerifiedOffEvidence("TX-NATIVE-OFF",time.monotonic())
        port=Port()
        app.execution_port=port
        app.recovery_quarantine_journal=journal
        authority=TelegramRecoveryAuthority()
        context=authority.issue(user_id=42,chat_id=42,
                                incident_id=journal.incident_binding()["incident_id"])
        service=OperatorRecoveryClearanceService(
            execution_port=port,journal=journal,
            operator_authority=authority,
            session_retirement=_ControllerSessionRetirement(app,str(session)))
        return session,quarantine,app,journal,guard,port,service,context

    def test_exact_initial_start_pending_retired_after_fake_off_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            session,quarantine,app,journal,guard,port,service,context = self.setup_pending(temp)
            result=asyncio.run(service.clear(context))
            self.assertTrue(result.cleared,result.reason)
            self.assertEqual(port.calls,1)
            self.assertFalse(session.exists(),"exact FIRST pending must be CAS-rolled-back to absence")
            self.assertFalse(guard.quarantined)
            self.assertFalse(journal.load().quarantined)
            self.assertEqual(journal.retirement_binding()["session_id"],"S-START")
            self.assertIsNone(app.charge_controller._v2_trace_session_id)

    def test_real_execution_port_virtual_autonomous_off_clearance_no_actuation(self):
        """Reuse the real ExecutionPort's Native AUTONOMOUS read-only proof.

        This is the actual software owner path with a virtual physical edge;
        no manufactured verified-off receipt is passed directly to the service.
        """
        from tools.rd6018_full_stack_dryrun import VirtualESP, build_port
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            session,quarantine,app,journal,_guard,_port,_service,_context=self.setup_pending(temp)
            esp=VirtualESP()
            self.assertTrue(esp.enter_autonomous())
            edge_port=build_port(esp)
            app.execution_port=edge_port
            authority=TelegramRecoveryAuthority()
            context=authority.issue(user_id=42,chat_id=42,
                      incident_id=journal.incident_binding()["incident_id"])
            service=OperatorRecoveryClearanceService(
                execution_port=edge_port,journal=journal,
                operator_authority=authority,
                session_retirement=_ControllerSessionRetirement(app,str(session)))
            async def run():
                async def publish():
                    await asyncio.sleep(.01)
                    esp.publish()
                callback=asyncio.create_task(publish())
                with patch("application.execution_port.NATIVE_OFF_EVIDENCE_TIMEOUT_S",.20):
                    result=await service.clear(context)
                await callback
                return result
            result=asyncio.run(run())
            self.assertTrue(result.cleared,result.reason)
            self.assertFalse(session.exists())
            self.assertFalse(journal.load().quarantined)
            self.assertFalse(edge_port.session_recovery_guard.quarantined)
            self.assertTrue(esp.autonomous)
            self.assertEqual(esp.commands,[])
            self.assertEqual(esp.rd.writes,[])
            self.assertEqual(esp.rd.fc03(18),(0,))

    def test_journal_write_failure_after_exact_rollback_retries_existing_incident(self):
        """The existing journal remains quarantined if its retirement write fails.

        A retry with new OFF evidence may finalize the same incident even
        though the pending CAS already restored the original absent file.
        """
        with tempfile.TemporaryDirectory() as temp:
            session,quarantine,app,journal,guard,port,service,context=self.setup_pending(temp)
            original=journal.retire
            def fail_retirement(**_kw):
                raise OSError("injected journal write failure")
            journal.retire=fail_retirement
            result=asyncio.run(service.clear(context))
            self.assertFalse(result.cleared)
            self.assertEqual(result.reason,"durable_retirement_failed")
            self.assertFalse(session.exists())
            self.assertTrue(guard.quarantined)
            self.assertTrue(journal.load().quarantined)
            journal.retire=original
            authority=TelegramRecoveryAuthority()
            second=authority.issue(user_id=42,chat_id=42,
                       incident_id=journal.incident_binding()["incident_id"])
            retried=OperatorRecoveryClearanceService(
                execution_port=port,journal=journal,
                operator_authority=authority,
                session_retirement=_ControllerSessionRetirement(app,str(session)))
            outcome=asyncio.run(retried.clear(second))
            self.assertTrue(outcome.cleared,outcome.reason)
            self.assertFalse(journal.load().quarantined)
            self.assertFalse(guard.quarantined)
            self.assertFalse(session.exists())
            self.assertEqual(port.calls,2)

    def test_missing_off_evidence_does_not_modify_pending_or_journal(self):
        with tempfile.TemporaryDirectory() as temp:
            session,quarantine,app,journal,guard,port,service,context = self.setup_pending(temp)
            before_session=session.read_bytes()
            before_journal=quarantine.read_bytes()
            port.prove=False
            result=asyncio.run(service.clear(context))
            self.assertFalse(result.cleared)
            self.assertEqual(session.read_bytes(),before_session)
            self.assertEqual(quarantine.read_bytes(),before_journal)
            self.assertTrue(guard.quarantined)

    def test_other_previous_session_and_identity_conflict_are_never_retired(self):
        for previous,mismatch in ((True,False),(False,True)):
            with self.subTest(previous=previous,mismatch=mismatch):
                with tempfile.TemporaryDirectory() as temp:
                    session,quarantine,app,journal,guard,port,service,context = self.setup_pending(
                        temp,previous=previous,mismatch=mismatch)
                    before_session=session.read_bytes()
                    before_journal=quarantine.read_bytes()
                    result=asyncio.run(service.clear(context))
                    self.assertFalse(result.cleared)
                    self.assertEqual(port.calls,0)
                    self.assertEqual(session.read_bytes(),before_session)
                    self.assertEqual(quarantine.read_bytes(),before_journal)
                    self.assertTrue(guard.quarantined)

if __name__ == "__main__":
    unittest.main()
