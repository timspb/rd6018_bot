"""Unified evidence is append-only and lives inside the existing SQLite DB."""
import json
import os
import tempfile
import unittest

import database
from unified_charge_journal import append_journal, init_journal, read_journal, find_unmatched_command_intents, inspect_journal_coverage


class UnifiedJournalTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.root = tempfile.TemporaryDirectory()
        self.previous = database.DB_PATH
        database.DB_PATH = os.path.join(self.root.name, "charge.db")
        await database.init_db()

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH = self.previous
        self.root.cleanup()

    async def rows(self):
        db = await database.get_db()
        async with db.execute("SELECT seq,category,source,session_id,event,payload_json "
                              "FROM charge_event_journal ORDER BY seq") as cur:
            return await cur.fetchall()

    async def test_raw_samples_and_legacy_log_share_ordered_stream(self):
        await database.add_record(14.7, 1.2, 17.64, 31)
        await database.add_charge_log("private operator text must not be copied")
        rows = await self.rows()
        self.assertEqual([r["category"] for r in rows], ["measurement", "operator"])
        self.assertEqual([r["seq"] for r in rows], [1, 2])
        self.assertEqual(json.loads(rows[0]["payload_json"])["voltage_v"], 14.7)
        self.assertNotIn("private operator text", rows[1]["payload_json"])
        db = await database.get_db()
        self.assertEqual((await (await db.execute("SELECT count(*) FROM sensor_history")).fetchone())[0], 1)
        self.assertEqual((await (await db.execute("SELECT count(*) FROM charge_log")).fetchone())[0], 1)

    async def test_session_event_reopen_persists_and_legacy_cleanup_does_not_delete(self):
        db = await database.get_db()
        await append_journal(db, category="lifecycle", source="v2", event="stage_transition",
                             session_id="s-123", payload={"from": "MAIN", "to": "MIX"},
                             observed_at_s=1720000000)
        await db.commit()
        await database.close_db()
        db = await database.get_db()
        await init_journal(db)
        await db.commit()
        await database.cleanup_old_records()
        rows = await self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["session_id"], "s-123")
        self.assertEqual(rows[0]["event"], "stage_transition")

    async def test_legacy_cleanup_preserves_old_sensor_log_and_sessions(self):
        from datetime import datetime, timedelta, timezone
        db = await database.get_db()
        old = (datetime.now(timezone.utc) - timedelta(days=365)).strftime(
            "%Y-%m-%dT%H:%M:%S") + "Z"
        await db.execute(
            "INSERT INTO sensor_history (timestamp,voltage,current,power,temp_ext) "
            "VALUES (?,?,?,?,?)", (old, 14.4, 1.2, 17.28, 25))
        await db.execute(
            "INSERT INTO charge_log (timestamp,message_text) VALUES (?,?)",
            (old, "historical-charge"))
        # Make more than 100 sessions so the historical truncation would
        # delete the oldest one if reintroduced.
        await db.executemany(
             "INSERT INTO charge_sessions (start_time, battery_type, ah_capacity, current_stage, status) "
            "VALUES (?,?,?,?,?)",
            [(old, "EFB", 72, "MAIN", "completed")] * 105)
        await db.commit()
        counts = {}
        for table in ("sensor_history", "charge_log", "charge_sessions"):
            async with db.execute("SELECT count(*) FROM " + table) as cursor:
                counts[table] = (await cursor.fetchone())[0]
        await database.cleanup_old_records()
        for table in counts:
            async with db.execute("SELECT count(*) FROM " + table) as cursor:
                self.assertEqual((await cursor.fetchone())[0], counts[table], table)
        async with db.execute("SELECT min(timestamp) FROM sensor_history") as cursor:
            self.assertEqual((await cursor.fetchone())[0], old)

    async def test_reject_unstructured_or_sensitive_fields(self):
        db = await database.get_db()
        for body in ({"api_token": "secret"}, {"password": "x"}, {"value": float("nan")},
                     {"x": "v" * 33000}):
            with self.subTest(body_key=next(iter(body))):
                with self.assertRaises(ValueError):
                    await append_journal(db, category="measurement", source="test", event="sample", payload=body)
        self.assertEqual(len(await self.rows()), 0)

    async def test_utc_observation_timestamps_match_legacy_records(self):
        from datetime import datetime, timezone
        await database.add_record(14.2, 0.7, 9.94, 30.0)
        db = await database.get_db()
        legacy = (await (await db.execute("SELECT timestamp FROM sensor_history LIMIT 1")).fetchone())[0]
        canonical = (await (await db.execute(
            "SELECT observed_at_s FROM charge_event_journal LIMIT 1")).fetchone())[0]
        expected = datetime.fromisoformat(legacy.replace("Z", "+00:00")).timestamp()
        self.assertLess(abs(canonical - expected), 1.0)
        self.assertLess(abs(canonical - datetime.now(timezone.utc).timestamp()), 10)

    async def test_atomic_rollback_after_failed_canonical_insert(self):
        from unittest.mock import patch
        import unified_charge_journal
        async def fail_insert(*args, **kwargs):
            raise RuntimeError("synthetic journal failure")
        with patch.object(unified_charge_journal, "append_journal", side_effect=fail_insert):
            await database.add_record(13.9, 1.2, 16.68, 29.0)
        db = await database.get_db()
        self.assertEqual((await (await db.execute("SELECT count(*) FROM sensor_history")).fetchone())[0], 0)
        self.assertEqual(len(await self.rows()), 0)
        await database.add_record(14.0, 0.8, 11.2, 30.0)
        self.assertEqual((await (await db.execute("SELECT count(*) FROM sensor_history")).fetchone())[0], 1)
        self.assertEqual(len(await self.rows()), 1)

    async def test_observed_changes_are_explicit_and_not_fabricated_commands(self):
        initial = {"output_on": True, "is_cv": True, "is_cc": False,
                   "set_voltage_v": 14.7, "stage": "MAIN", "control_owner": "AUTO",
                   "ovp_triggered": False, "ocp_triggered": False}
        await database.add_record(14.7, 1.0, 14.7, 29., context=initial)
        await database.add_record(14.7, 1.0, 14.7, 29., context=initial)
        self.assertEqual([r["category"] for r in await self.rows()], ["lifecycle", "measurement", "measurement"])
        changed = dict(initial, output_on=False, is_cv=False, is_cc=True,
                       set_voltage_v=15.0, stage="MIX", control_owner="UNMANAGED",
                       ovp_triggered=True)
        await database.add_record(0., 0., 0., 29., context=changed)
        rows = await self.rows()
        events = [(r["category"], r["event"]) for r in rows]
        self.assertIn(("lifecycle", "output_state_observed_change"), events)
        self.assertIn(("lifecycle", "stage_observed_change"), events)
        self.assertIn(("lifecycle", "owner_observed_change"), events)
        self.assertIn(("lifecycle", "cc_flag_observed_change"), events)
        self.assertIn(("lifecycle", "cv_flag_observed_change"), events)
        self.assertIn(("command", "set_voltage_readback_change"), events)
        self.assertIn(("protection", "ovp_flag_observed_change"), events)
        self.assertEqual(events[-1], ("measurement", "telemetry_sample"))
        assert all(json.loads(r["payload_json"]).get("causation") == "unknown_from_readback"
                   for r in rows if r["source"] == "telemetry_observed_diff")

    async def test_context_rejects_unsupported_fields_and_rolls_back(self):
        await database.add_record(14.0, 1.0, 14.0, 25.0, context={"user_secret": "x"})
        self.assertEqual(len(await self.rows()), 0)
        db = await database.get_db()
        self.assertEqual((await (await db.execute("SELECT count(*) FROM sensor_history")).fetchone())[0], 0)

    async def test_existing_event_cannot_be_changed_or_deleted(self):
        import sqlite3
        db = await database.get_db()
        await append_journal(db, category="lifecycle", source="test",
                             event="start", payload={"state": "on"})
        await db.commit()
        for query in ("UPDATE charge_event_journal SET event='rewrite' WHERE seq=1",
                      "DELETE FROM charge_event_journal WHERE seq=1"):
            with self.subTest(query=query):
                with self.assertRaises(sqlite3.IntegrityError):
                    await db.execute(query)
                await db.rollback()
        self.assertEqual((await self.rows())[0]["event"], "start")

    async def test_cursor_pagination_and_session_filter(self):
        db = await database.get_db()
        for i in range(7):
            await append_journal(db, category="lifecycle", source="test",
                                 event="tick", session_id="s-a" if i % 2 == 0 else "s-b",
                                 observed_at_s=1000 + i, payload={"index": i})
        await db.commit()
        page1 = await read_journal(db, limit=3)
        page2 = await read_journal(db, after_seq=page1[-1]["seq"], limit=3)
        page3 = await read_journal(db, after_seq=page2[-1]["seq"], limit=3)
        self.assertEqual([e["payload"]["index"] for e in page1 + page2 + page3], list(range(7)))
        filtered = await read_journal(db, session_id="s-a", limit=100)
        self.assertEqual([e["payload"]["index"] for e in filtered], [0, 2, 4, 6])
        with self.assertRaises(ValueError):
            await read_journal(db, limit=1001)
        with self.assertRaises(ValueError):
            await read_journal(db, after_seq=-1)

    async def test_operational_event_post_action_and_failure_is_non_authoritative(self):
        recorded = await database.record_operational_event(
            category="receipt", source="execution_port", event="off_verified",
            session_id="s-off", payload={"operation": "request_verified_off", "verified": True})
        self.assertTrue(recorded)
        self.assertEqual((await read_journal(await database.get_db(), session_id="s-off"))[0]["event"], "off_verified")
        self.assertFalse(await database.record_operational_event(
            category="bad", source="execution_port", event="should_not_write", payload={}))
        self.assertEqual(len(await self.rows()), 1)
        database.TRACE_CAPTURE_READY = False
        self.assertFalse(await database.record_operational_event(
            category="receipt", source="execution_port", event="ignored", payload={}))
        database.TRACE_CAPTURE_READY = True

    async def test_physical_port_result_logged_after_owner_action(self):
        from application.execution_port import ExecutionPort
        class FakeOwner:
            called = 0
            async def turn_off(self):
                self.called += 1
                return True
            async def set_voltage(self, value):
                self.called += 1
                return True
        owner = FakeOwner()
        port = ExecutionPort(owner)
        self.assertTrue(await port.request_verified_off())
        self.assertTrue(await port.program_voltage(14.7))
        self.assertEqual(owner.called, 2)
        rows = await read_journal(await database.get_db())
        self.assertEqual([r["event"] for r in rows],
                         ["physical_port_operation_result", "operation_intent_before_dispatch",
                          "physical_port_operation_result"])
        self.assertEqual([r["payload"]["operation"] for r in rows],
                         ["request_verified_off", "program_voltage", "program_voltage"])
        self.assertEqual(rows[1]["payload"]["requested_value"], 14.7)
        self.assertEqual(rows[-1]["payload"]["requested_value"], 14.7)
        self.assertEqual(rows[1]["payload"]["correlation_id"], rows[-1]["payload"]["correlation_id"])
        self.assertTrue(rows[-1]["payload"]["preintent_recorded"])
        self.assertEqual(rows[0]["payload"]["returned_bool"], True)

    async def test_normal_intent_survives_exception_with_correlated_receipt(self):
        from application.execution_port import ExecutionPort
        class FakeOwner:
            async def set_voltage(self, value):
                raise RuntimeError("synthetic voltage failure")
        port = ExecutionPort(FakeOwner())
        with self.assertRaisesRegex(RuntimeError, "synthetic voltage failure"):
            await port.program_voltage(14.8)
        events = await read_journal(await database.get_db())
        self.assertEqual([e["event"] for e in events],
                         ["operation_intent_before_dispatch", "physical_port_operation_result"])
        self.assertEqual(events[0]["payload"]["correlation_id"],
                         events[1]["payload"]["correlation_id"])
        self.assertEqual(events[1]["payload"]["exception_type"], "RuntimeError")
        self.assertNotIn("synthetic voltage failure", json.dumps(events))

    async def test_journal_preintent_write_failure_must_not_block_normal_operation(self):
        from unittest.mock import patch
        from application.execution_port import ExecutionPort
        class FakeOwner:
            called = 0
            async def set_voltage(self, value):
                self.called += 1
                return True
        owner = FakeOwner()
        port = ExecutionPort(owner)
        import database as storage
        original = storage.record_operational_event
        async def fail_intent(*, category, **kwargs):
            if category == "command":
                return False
            return await original(category=category, **kwargs)
        with patch.object(storage, "record_operational_event", side_effect=fail_intent):
            self.assertTrue(await port.program_voltage(14.4))
        self.assertEqual(owner.called, 1)
        events = await read_journal(await database.get_db())
        self.assertEqual([e["event"] for e in events], ["physical_port_operation_result"])
        self.assertFalse(events[0]["payload"]["preintent_recorded"])
    async def test_unmatched_intent_is_unknown_never_a_replay_instruction(self):
        db = await database.get_db()
        await append_journal(db, category="command", source="execution_port",
                             event="operation_intent_before_dispatch",
                             payload={"operation": "program_current",
                                      "correlation_id": "synthetic-crash"})
        await db.commit()
        unmatched = await find_unmatched_command_intents(db)
        self.assertEqual(len(unmatched), 1)
        self.assertEqual(unmatched[0]["outcome"], "unknown_requires_readback")
        self.assertEqual(unmatched[0]["operation"], "program_current")
        await append_journal(db, category="receipt", source="execution_port",
                             event="physical_port_operation_result",
                             payload={"operation": "program_current",
                                      "correlation_id": "synthetic-crash", "returned_bool": True})
        await db.commit()
        self.assertEqual(await find_unmatched_command_intents(db), [])
        with self.assertRaises(ValueError):
            await find_unmatched_command_intents(db, limit=0)
    async def test_coverage_detects_missing_stale_and_unpaired_events(self):
        db = await database.get_db()
        empty = await inspect_journal_coverage(db, now_s=300)
        self.assertIn("no_telemetry_samples", empty["problems"])
        await database.add_record(14.3, 1.0, 14.3, 29.)
        state = await inspect_journal_coverage(db)
        self.assertEqual(state["problems"], [])
        self.assertFalse(state["coverage_proven_complete"])
        aged = await inspect_journal_coverage(db, now_s=state["telemetry_age_s"] + 2e10)
        self.assertIn("telemetry_stale", aged["problems"])
        await append_journal(db, category="command", source="execution_port",
                             event="operation_intent_before_dispatch",
                             payload={"operation": "program_voltage",
                                      "correlation_id": "missing-receipt"})
        await append_journal(db, category="receipt", source="execution_port",
                             event="physical_port_operation_result",
                             payload={"operation": "program_current",
                                      "preintent_recorded": False})
        await db.commit()
        await append_journal(db, category="receipt", source="execution_port",
                             event="physical_port_operation_result",
                             payload={"operation": "request_verified_off",
                                      "preintent_recorded": False})
        await db.commit()
        alert = await inspect_journal_coverage(db)
        self.assertIn("unmatched_precommand_intents", alert["problems"])
        self.assertIn("receipts_missing_preintent", alert["problems"])
        self.assertEqual(alert["unmatched_intents_in_window"], 1)
        with self.assertRaises(ValueError):
            await inspect_journal_coverage(db, event_window=0)
    async def test_owner_exception_preserved_after_journal_attempt(self):
        from application.execution_port import ExecutionPort
        class FakeOwner:
            async def turn_off(self):
                raise RuntimeError("synthetic physical transport failure")
        port = ExecutionPort(FakeOwner())
        with self.assertRaisesRegex(RuntimeError, "synthetic physical transport failure"):
            await port.request_verified_off()
        rows = await read_journal(await database.get_db())
        self.assertEqual(rows[0]["payload"]["exception_type"], "RuntimeError")
        self.assertNotIn("synthetic physical transport failure", json.dumps(rows[0]))

    async def test_parallel_telemetry_writers_preserve_sequence(self):
        import asyncio
        await asyncio.gather(*[database.add_record(14.0, 1.0, 14.0, 25.0)
                               for _ in range(20)])
        rows = await self.rows()
        self.assertEqual([row["seq"] for row in rows], list(range(1, 21)))
        db = await database.get_db()
        self.assertEqual((await (await db.execute("SELECT count(*) FROM sensor_history")).fetchone())[0], 20)

    async def test_nested_secrets_cannot_bypass_journal_validation(self):
        db = await database.get_db()
        with self.assertRaises(ValueError):
            await append_journal(db, category="fault", source="test", event="malformed",
                                 payload={"nested": {"operator_password": "do-not-store"}})
        self.assertEqual(len(await self.rows()), 0)

    async def test_hands_off_session_stitches_through_restart_and_closes(self):
        values = {"output_on": True, "control_owner": "HANDS_OFF",
                  "is_cv": False, "is_cc": True}
        await database.add_record(16.4, 3.0, 49.2, 32., context=values)
        first = await read_journal(await database.get_db())
        sid = first[0]["session_id"]
        self.assertTrue(sid.startswith("observed:"))
        self.assertEqual(first[0]["event"], "observed_session_opened")
        await database.close_db()
        await database.init_db()
        await database.add_record(16.3, 2.5, 40.75, 32., context=values)
        after_restart = await read_journal(await database.get_db(), session_id=sid)
        self.assertEqual(len([x for x in after_restart if x["category"] == "measurement"]), 2)
        await database.add_record(0., 0., 0., 31., context=dict(values, output_on=False))
        end = await read_journal(await database.get_db(), session_id=sid)
        self.assertIn("observed_session_closed", [e["event"] for e in end])
        await database.add_record(16.2, 1.0, 16.2, 31., context=values)
        latest = await read_journal(await database.get_db())
        opened = [x for x in latest if x["event"] == "observed_session_opened"]
        self.assertEqual(len(opened), 2)
        self.assertNotEqual(opened[0]["session_id"], opened[1]["session_id"])
        self.assertTrue(all(x["payload"]["actual_start_or_stop_time_unknown"] for x in opened))

    async def test_authoritative_session_id_wins_over_observed_epoch(self):
        values = {"output_on": True, "control_owner": "AUTO"}
        await database.add_record(14.7, 0.5, 7.35, 25., context=values,
                                  session_id="canonical-session-1")
        rows = await read_journal(await database.get_db())
        self.assertTrue(rows)
        self.assertEqual({e["session_id"] for e in rows}, {"canonical-session-1"})

    async def test_source_health_transition_written_with_measurement(self):
        from runtime.charge.telemetry_source_evidence import summarize_sources
        from datetime import datetime, timezone, timedelta
        now = datetime.now(timezone.utc)
        def evidence(age):
            stamp = (now - timedelta(seconds=age)).isoformat()
            live = {"_meta": {"output_state_code_v2": {
                "status": "ok", "last_reported": stamp}},
                "output_state_code_v2": 1}
            return summarize_sources(live, now_epoch_s=now.timestamp())
        await database.add_record(14.2, 1.0, 14.2, 25.0,
                                  context={"source_evidence": evidence(55)})
        await database.add_record(14.2, 1.0, 14.2, 25.0,
                                  context={"source_evidence": evidence(1)})
        rows = await read_journal(await database.get_db())
        changes = [item for item in rows if item["event"] == "source_health_changed"]
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["payload"]["source_key"], "output_state_code_v2")
        self.assertEqual(changes[0]["payload"]["before"], "stale_or_invalid")
        self.assertEqual(changes[0]["payload"]["after"], "fresh")
        self.assertEqual(rows[-1]["event"], "telemetry_sample")
    async def test_source_and_category_validation(self):
        db = await database.get_db()
        with self.assertRaises(ValueError):
            await append_journal(db, category="invalid", source="test", event="state", payload={})
        with self.assertRaises(ValueError):
            await append_journal(db, category="fault", source="", event="state", payload={})
        self.assertEqual(len(await self.rows()), 0)


if __name__ == "__main__":
    unittest.main()
