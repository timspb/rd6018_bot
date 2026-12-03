import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock

import aiosqlite

if os.name != "posix":
    raise unittest.SkipTest(
        "D063 sidecar contract uses POSIX fcntl locking; exercised on Linux"
    )
from tools.voltage_relaxation_sidecar import (
    PassiveCollector, read_session, validated_session, SAFE_WAIT_STAGE,
)


def document(stage=SAFE_WAIT_STAGE, profile="EFB", session="s42"):
    return {
        "stage": stage, "profile": profile,
        "safe_wait_start": 9000.0, "safe_wait_next_stage": "Done",
        "v2_trace_session_id": session, "v2_battery_id": "test-battery",
    }


def composite_rest_document(operation="native"):
    d = document(stage="Preparation")
    receipt = {
        "version": 1, "session_id": "s42", "battery_id": "test-battery",
        "source": "execution_port_native_r18_off",
        "off_witness": "execution-port-off:simulated-composite",
        "observed_at_s": 10000.,
        "model_full_charge_qualified": False,
        "postcharge_rest_qualified": False,
        "authorizes_next_stage": False,
    }
    d["research_composite_session_v1"] = {
        "schema": 1, "session_id": "s42", "battery_id": "test-battery",
        "program_id": "service", "program_version": 1,
        "program_snapshot": {
            "id": "service", "version": 1, "battery_id": "test-battery",
            "stages": [{"id": "diag", "operation": "diagnostics"},
                       {"id": "charge", "operation": operation},
                       {"id": "rest", "operation": "rest"},
                       {"id": "load", "operation": "capacity"}],
        },
        "cursor_position": 2, "current_stage": "rest",
        "completed": ["diag", "charge"],
        "stage_results": [{"stage": "diag", "visit": 1},
                          {"stage": "charge", "visit": 1,
                           "outcome": "COMPLETED", "next_stage": "rest",
                           "verified_off_reference": receipt["off_witness"],
                           "observed": {"native_model_terminal": receipt}}],
        "halted": False, "finished": False, "resumed_automatically": False,
        "pending_off_command": None, "pending_native_enable_command": None,
    }
    return d


def canonical_live(voltage=13.2, output="off"):
    return {
        "battery_voltage": voltage, "current": 0, "switch": output, "temp_ext": 21.0,
        "_meta": {key: {"status": "ok", "age_s": 1.0}
                  for key in ("battery_voltage", "current", "switch")},
    }


class SessionTests(unittest.TestCase):
    def test_authentic_stage_and_source_recognized(self):
        parsed = validated_session(document(), file_mtime_s=9999, observed_at_s=10000)
        self.assertEqual(parsed["continuation"], "DONE")
        self.assertEqual(parsed["profile"], "EFB")

    def test_recovery_safe_wait_recognized(self):
        d = document(profile="Ca/Ca")
        d["safe_wait_next_stage"] = "Main Charge"
        p = validated_session(d, file_mtime_s=9999, observed_at_s=10000)
        self.assertEqual(p["continuation"], "MAIN")

    def test_agm_never_eligible(self):
        self.assertIsNone(validated_session(document(profile="AGM"), file_mtime_s=9999, observed_at_s=10000))

    def test_missing_trace_id_rejected(self):
        d = document()
        d.pop("v2_trace_session_id")
        self.assertIsNone(validated_session(d, file_mtime_s=9999, observed_at_s=10000))

    def test_idle_never_eligible(self):
        self.assertIsNone(validated_session(document(stage="Idle"), file_mtime_s=9999, observed_at_s=10000))

    def test_done_requires_same_session_post_native_off_receipt(self):
        done = document(stage="Done")
        done.update(completion_kind="terminal", output_intent="off",
                    terminal_session_id="s42", saved_at=9990.)
        self.assertIsNone(validated_session(done, file_mtime_s=10000,
                                             observed_at_s=10001))
        done["normal_terminal_off_observed_v1"] = {
            "version": 1, "session_id": "s42", "battery_id": "test-battery",
            "source": "execution_port_native_r18_off",
            "off_witness": "execution-port-off:simulated",
            "observed_at_s": 10000.,
            "model_full_charge_qualified": False,
            "postcharge_rest_qualified": False,
            "authorizes_next_stage": False,
        }
        accepted = validated_session(done, file_mtime_s=10000,
                                     observed_at_s=10650)
        self.assertEqual(accepted["stage"], "Done")
        self.assertEqual(accepted["safe_wait_epoch_s"], 10000.)
        self.assertEqual(accepted["continuation"], "DONE")
        self.assertIsNone(validated_session(done, file_mtime_s=10000,
                                              observed_at_s=14001))
        for mutation in (
            {"terminal_session_id": "s-other"},
            {"completion_kind": "storage"}, {"output_intent": "on"},
            {"v2_battery_id": "foreign"},
            {"normal_terminal_off_observed_v1": {
                **done["normal_terminal_off_observed_v1"],
                "postcharge_rest_qualified": True}},
        ):
            with self.subTest(mutation=mutation):
                self.assertIsNone(validated_session(
                    {**done, **mutation}, file_mtime_s=10000,
                    observed_at_s=10030))

    def test_composite_rest_observes_original_normal_and_finish_terminal(self):
        for operation in ("native", "finish"):
            with self.subTest(operation=operation):
                d = composite_rest_document(operation)
                parsed = validated_session(d, file_mtime_s=15000, observed_at_s=15001)
                self.assertEqual(parsed["safe_wait_epoch_s"], 10000.)
                self.assertEqual(parsed["continuation"], "DONE")
                self.assertEqual(parsed["session_id"], "s42")

    def test_composite_native_preserves_original_safe_wait_observation(self):
        d = composite_rest_document()
        d["stage"] = SAFE_WAIT_STAGE
        d["safe_wait_start"] = 10000.
        d["safe_wait_next_stage"] = "Main Charge"
        d["research_composite_session_v1"].update(current_stage="charge",cursor_position=1)
        accepted = validated_session(d, file_mtime_s=10010, observed_at_s=10011)
        self.assertEqual(accepted["continuation"], "MAIN")
        d["research_composite_session_v1"].update(current_stage="load",cursor_position=3)
        self.assertIsNone(validated_session(d, file_mtime_s=10010, observed_at_s=10011))

    def test_composite_rest_never_guesses_from_other_stage_or_old_receipt(self):
        for mutation in (
            {"halted": True}, {"finished": True},
            {"current_stage": "load", "cursor_position": 3},
            {"current_stage": "charge", "cursor_position": 1},
            {"pending_off_command": {}}, {"pending_native_enable_command": {}},
            {"session_id": "other"}, {"battery_id": "other"},
            {"resumed_automatically": True},
        ):
            with self.subTest(mutation=mutation):
                d = composite_rest_document()
                d["research_composite_session_v1"].update(mutation)
                self.assertIsNone(validated_session(d, file_mtime_s=15000, observed_at_s=15001))
        for operation in ("step", "mix", "desulf"):
            self.assertIsNone(validated_session(composite_rest_document(operation),
                                               file_mtime_s=10010, observed_at_s=10011))
        d = composite_rest_document()
        event = d["research_composite_session_v1"]["stage_results"][-1]
        event["observed"]["native_model_terminal"]["session_id"] = "old-session"
        self.assertIsNone(validated_session(d, file_mtime_s=10010, observed_at_s=10011))
        self.assertIsNone(validated_session(composite_rest_document(),
                                           file_mtime_s=10010, observed_at_s=15000))

    def test_stale_or_future_session_file_rejected(self):
        d = document()
        self.assertIsNone(validated_session(d, file_mtime_s=9000, observed_at_s=10000))
        self.assertIsNone(validated_session(d, file_mtime_s=10001, observed_at_s=10000))

    def test_bad_epochs_and_destination_rejected(self):
        for start in (None, -1, 0, "broken", True, 11000):
            d = document()
            d["safe_wait_start"] = start
            self.assertIsNone(validated_session(d, file_mtime_s=9999, observed_at_s=10000))
        d = document()
        d["safe_wait_next_stage"] = "Mix Mode"
        self.assertIsNone(validated_session(d, file_mtime_s=9999, observed_at_s=10000))

    def test_missing_corrupt_and_real_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "charge_session.json"
            self.assertIsNone(read_session(p, now_s=10000))
            p.write_text("{bad")
            os.utime(p, (9999, 9999))
            self.assertIsNone(read_session(p, now_s=10000))
            p.write_text(json.dumps(document()))
            os.utime(p, (9999, 9999))
            self.assertEqual(read_session(p, now_s=10000)["profile"], "EFB")


class CollectorTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "charge_session.json"
        self.db = await aiosqlite.connect(":memory:")
        self.collector = PassiveCollector(session_file=self.path)

    async def asyncTearDown(self):
        await self.db.close()

    async def count(self):
        cur = await self.db.execute("SELECT COUNT(*) FROM voltage_relaxation_samples")
        return (await cur.fetchone())[0]

    async def test_no_session_makes_no_ha_calls_or_records(self):
        ha = AsyncMock()
        result = await self.collector.poll(self.db, ha, now_s=10000)
        self.assertEqual(result["status"], "no_eligible_safe_wait")
        ha.get_all_live.assert_not_awaited()
        self.assertEqual(await self.count(), 0)

    async def test_real_session_inserts_sample(self):
        self.path.write_text(json.dumps(document()))
        os.utime(self.path, (9999, 9999))
        ha = AsyncMock()
        ha.get_all_live.return_value = canonical_live()
        result = await self.collector.poll(self.db, ha, now_s=10000)
        self.assertEqual(result["status"], "sample_written")
        self.assertEqual(await self.count(), 1)

    async def test_normal_done_collects_only_after_confirmed_off(self):
        done = document(stage="Done")
        done.update(completion_kind="terminal", output_intent="off",
                    terminal_session_id="s42", saved_at=9990.)
        self.path.write_text(json.dumps(done))
        os.utime(self.path, (10000, 10000))
        ha = AsyncMock()
        ha.get_all_live.return_value = canonical_live()
        first = await self.collector.poll(self.db, ha, now_s=10010)
        self.assertEqual(first["status"], "no_eligible_safe_wait")
        ha.get_all_live.assert_not_awaited()
        done["normal_terminal_off_observed_v1"] = {
            "version": 1, "session_id": "s42", "battery_id": "test-battery",
            "source": "execution_port_native_r18_off",
            "off_witness": "execution-port-off:simulated",
            "observed_at_s": 10000.,
            "model_full_charge_qualified": False,
            "postcharge_rest_qualified": False,
            "authorizes_next_stage": False,
        }
        self.path.write_text(json.dumps(done))
        os.utime(self.path, (10000, 10000))
        result = await self.collector.poll(self.db, ha, now_s=10060)
        self.assertEqual(result["status"], "sample_written")
        self.assertEqual(await self.count(), 1)
        result = await self.collector.poll(self.db, ha, now_s=10120)
        self.assertEqual(result["status"], "sample_written")
        self.assertEqual(await self.count(), 2)
        ha.get_all_live.return_value = canonical_live(output="on")
        self.assertEqual((await self.collector.poll(
            self.db, ha, now_s=10180))["status"], "no_fresh_off_evidence")
        ha.get_all_live.return_value = canonical_live()
        result = await self.collector.poll(self.db, ha, now_s=10240)
        self.assertEqual(result["status"], "no_fresh_off_evidence")
        cur = await self.db.execute(
            "SELECT COUNT(*) FROM voltage_relaxation_runs")
        self.assertEqual((await cur.fetchone())[0], 1)
        # Restart cannot resurrect a known-interrupted old battery identity.
        restarted = PassiveCollector(session_file=self.path)
        self.assertEqual((await restarted.poll(
            self.db, ha, now_s=10300))["status"], "no_fresh_off_evidence")
        self.assertEqual((await self.collector.poll(
            self.db, ha, now_s=14001))["status"], "no_eligible_safe_wait")

    async def test_active_composite_rest_records_and_stops_before_load(self):
        d = composite_rest_document()
        ha = AsyncMock()
        ha.get_all_live.return_value = canonical_live()
        for stamp in (10030, 10060, 10090):
            self.path.write_text(json.dumps(d))
            os.utime(self.path, (stamp-1, stamp-1))
            self.assertEqual((await self.collector.poll(
                self.db, ha, now_s=stamp))["status"], "sample_written")
        self.assertEqual(await self.count(), 3)
        # Existing scientific producer reads the REAL original D063 tables;
        # independent isolation is deliberately synthetic in this test only.
        from application.postcharge_rest_completion import qualify_recorded_postcharge_rest
        from runtime.discharge.charge_preparation import ReviewedFullChargePreparation
        charge = ReviewedFullChargePreparation(
            battery_id="test-battery", model_profile_reference="manufacturer:model",
            charge_session_reference="s42",
            physical_off_reference="execution-port-off:simulated-composite",
            independent_review_reference="virtual:model-endpoint",
            completed_at_s=10000., model_profile_applicability_reviewed=True,
            model_charge_endpoint_reviewed=True, physical_off_independently_reviewed=True)
        args=dict(charge=charge,model_rest_method_reference="model:rest",
                  minimum_rest_s=60.,maximum_battery_temp_span_c=1.,
                  maximum_reported_rest_current_a=.01)
        self.assertIsNone(await qualify_recorded_postcharge_rest(
            self.db,**args,isolation_review=lambda *args: None))
        review=await qualify_recorded_postcharge_rest(
            self.db,**args,isolation_review=lambda *args: "virtual:independent-isolation")
        self.assertTrue(review.valid_for(charge))
        d["research_composite_session_v1"].update(current_stage="load", cursor_position=3)
        self.path.write_text(json.dumps(d))
        os.utime(self.path, (10119, 10119))
        self.assertEqual((await self.collector.poll(
            self.db, ha, now_s=10120))["status"], "no_eligible_safe_wait")
        self.assertEqual(await self.count(), 3)

    async def test_unknown_output_refuses_sample(self):
        self.path.write_text(json.dumps(document()))
        os.utime(self.path, (9999, 9999))
        ha = AsyncMock()
        ha.get_all_live.return_value = canonical_live(output="unavailable")
        result = await self.collector.poll(self.db, ha, now_s=10000)
        self.assertEqual(result["status"], "no_fresh_off_evidence")
        self.assertEqual(await self.count(), 0)

    async def test_stale_file_after_valid_run_closes_segment(self):
        self.path.write_text(json.dumps(document()))
        os.utime(self.path, (9999, 9999))
        ha = AsyncMock()
        ha.get_all_live.return_value = canonical_live()
        await self.collector.poll(self.db, ha, now_s=10000)
        result = await self.collector.poll(self.db, ha, now_s=10900)
        self.assertEqual(result["status"], "no_eligible_safe_wait")
        cur = await self.db.execute("SELECT status FROM voltage_relaxation_runs")
        self.assertEqual((await cur.fetchone())[0], "closed")


if __name__ == "__main__":
    unittest.main()
