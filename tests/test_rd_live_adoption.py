import asyncio
import json
import tempfile
import time
import unittest
from datetime import datetime, timezone

from ha_history import ContinuousOnEvidence, MixHistoryEvidence
from pb_domain import BatteryChemistry
from rd_live_adoption import (
    HandsOffMixObserver,
    LiveMixObserverMode,
    LiveMixObserverState,
    LiveMixPreview,
)
from signal_analyzer import SignalAnalysis, SignalEvent, SignalMetrics


class FakeGuard:
    def __init__(self, live):
        self.live = dict(live)

    async def _raw_live(self):
        return dict(self.live)


class FakeManager:
    def __init__(self, live):
        self.hands_off = True
        self.guard = FakeGuard(live)
        self.off_calls = 0
        self.fail_off = False
        self.unconfirmed_off = False

    async def operator_output_off(self, entity_id=None):
        self.off_calls += 1
        if self.fail_off:
            raise RuntimeError("synthetic OFF confirmation failure")
        if self.unconfirmed_off:
            return False
        self.guard.live["switch"] = "off"
        return True


class FakeApp:
    def __init__(self, manager):
        self.ENTITY_MAP = {"switch": "switch.rd"}
        self.notices = []
        self.manager = manager

    def _charge_notify(self, message, critical=False):
        self.notices.append((str(message), bool(critical)))


class AlwaysDeltaAnalyzer:
    def __init__(self):
        self.reset_calls = []
        self.observe_calls = []

    def reset_stage(self, stage_name, *, target_voltage_v=None):
        self.reset_calls.append((stage_name, target_voltage_v))

    def observe(self, sample):
        self.observe_calls.append(sample)
        metrics = SignalMetrics(
            d_voltage_v_per_min=0.0,
            d_current_a_per_min=0.01,
            d_temp_c_per_min=0.0,
            current_min_a=0.8,
            seconds_since_current_min=300.0,
            delta_current_from_min_a=0.3,
            reversal_threshold_a=0.24,
            current_plateau_span_a=0.02,
            current_plateau_center_a=1.0,
            reversal_confirmations=3,
        )
        return SignalAnalysis(
            sample=sample,
            metrics=metrics,
            events=frozenset({SignalEvent.END_OF_CHARGE_LIKELY}),
        )


def _iso(offset_s=0.0):
    return datetime.fromtimestamp(time.time() + float(offset_s), tz=timezone.utc).isoformat()


def live_state(*, source_ts=None, set_i=1.0):
    timestamp = source_ts or _iso(-60.0)
    return {
        "switch": "on",
        "battery_voltage": 16.4,
        "voltage": 16.55,
        "current": 0.90,
        "temp_ext": 27.0,
        "set_voltage": 16.55,
        "set_current": set_i,
        "ovp": 16.75,
        "ocp": 1.20,
        "regulation_code": 1,
        "_meta": {
            "current": {"last_reported": timestamp},
            "battery_voltage": {"last_reported": timestamp},
            "temp_ext": {"last_reported": timestamp},
            "regulation_code": {"last_reported": timestamp},
        },
    }


def set_source_report(manager, timestamp):
    manager.guard.live["_meta"] = {
        key: {"last_reported": timestamp}
        for key in ("current", "battery_voltage", "temp_ext", "regulation_code")
    }


def preview_from_live(live):
    fingerprint = HandsOffMixObserver.fingerprint_from_live(live)
    assert fingerprint is not None
    return LiveMixPreview(
        battery_id="Baic72",
        chemistry=BatteryChemistry.CA_CA,
        capacity_ah=72.0,
        fingerprint=fingerprint,
        history=MixHistoryEvidence(
            fetched_at_s=time.time(),
            output=ContinuousOnEvidence(True, time.time() - 3600.0, 3600.0, "test", 2),
        ),
    )


class LiveMixObserverTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_is_hands_off_only_and_never_reprograms_rd(self):
        with tempfile.TemporaryDirectory() as tmp:
            live = live_state()
            manager = FakeManager(live)
            app = FakeApp(manager)
            observer = HandsOffMixObserver(
                app,
                manager,
                state_file=f"{tmp}/observer.json",
                poll_s=3600,
            )
            preview = preview_from_live(live)

            await observer.start(preview, mode=LiveMixObserverMode.OBSERVE_ONLY)
            self.assertTrue(observer.active)
            self.assertFalse(observer.actuator_authority)
            self.assertEqual(manager.off_calls, 0)
            self.assertEqual(manager.guard.live["set_voltage"], 16.55)
            self.assertEqual(manager.guard.live["set_current"], 1.0)
            await observer.cancel()

    async def test_toctou_setpoint_change_rejects_start_without_actuation(self):
        with tempfile.TemporaryDirectory() as tmp:
            live = live_state(set_i=1.0)
            manager = FakeManager(live)
            app = FakeApp(manager)
            observer = HandsOffMixObserver(
                app,
                manager,
                state_file=f"{tmp}/observer.json",
                poll_s=3600,
            )
            preview = preview_from_live(live)
            manager.guard.live["set_current"] = 1.5

            with self.assertRaisesRegex(RuntimeError, "setpoints changed"):
                await observer.start(preview, mode=LiveMixObserverMode.DELTA_THEN_OFF)

            self.assertFalse(observer.active)
            self.assertEqual(manager.off_calls, 0)

    async def test_history_and_pre_activation_live_report_cannot_seed_delta(self):
        with tempfile.TemporaryDirectory() as tmp:
            live = live_state(source_ts=_iso(-30.0))
            manager = FakeManager(live)
            app = FakeApp(manager)
            observer = HandsOffMixObserver(
                app,
                manager,
                state_file=f"{tmp}/observer.json",
                poll_s=3600,
            )
            fake = AlwaysDeltaAnalyzer()
            observer.analyzer = fake

            await observer.start(preview_from_live(live), mode=LiveMixObserverMode.OBSERVE_ONLY)
            await observer.observe_once()

            self.assertEqual(fake.reset_calls, [("Adopted Mix observer", 16.55)])
            self.assertEqual(fake.observe_calls, [])
            self.assertIsNone(observer.finish_hold_started_at_s)

            set_source_report(manager, _iso(1.0))
            await observer.observe_once()
            self.assertEqual(len(fake.observe_calls), 1)
            self.assertIsNotNone(observer.finish_hold_started_at_s)
            await observer.cancel()

    async def test_duplicate_ha_source_report_does_not_accumulate_delta(self):
        with tempfile.TemporaryDirectory() as tmp:
            live = live_state()
            manager = FakeManager(live)
            app = FakeApp(manager)
            observer = HandsOffMixObserver(
                app,
                manager,
                state_file=f"{tmp}/observer.json",
                poll_s=3600,
            )
            fake = AlwaysDeltaAnalyzer()
            observer.analyzer = fake
            await observer.start(preview_from_live(live), mode=LiveMixObserverMode.OBSERVE_ONLY)
            set_source_report(manager, _iso(1.0))

            await observer.observe_once()
            await observer.observe_once()

            self.assertEqual(len(fake.observe_calls), 1)
            await observer.cancel()

    async def test_external_setpoint_change_requires_another_fresh_source_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            live = live_state()
            manager = FakeManager(live)
            app = FakeApp(manager)
            observer = HandsOffMixObserver(
                app,
                manager,
                state_file=f"{tmp}/observer.json",
                poll_s=3600,
            )
            fake = AlwaysDeltaAnalyzer()
            observer.analyzer = fake
            await observer.start(preview_from_live(live), mode=LiveMixObserverMode.OBSERVE_ONLY)
            set_source_report(manager, _iso(1.0))
            await observer.observe_once()
            self.assertIsNotNone(observer.finish_hold_started_at_s)
            first_observations = len(fake.observe_calls)

            manager.guard.live["set_current"] = 0.8
            # This report already existed when the changed setpoint was detected, so
            # it must only reset evidence, not seed the new epoch.
            set_source_report(manager, _iso(0.0))
            await observer.observe_once()
            self.assertIsNone(observer.finish_hold_started_at_s)
            self.assertEqual(len(fake.observe_calls), first_observations)

            set_source_report(manager, _iso(2.0))
            await observer.observe_once()
            self.assertEqual(len(fake.observe_calls), first_observations + 1)
            self.assertIsNotNone(observer.finish_hold_started_at_s)
            await observer.cancel()

    async def test_delta_then_off_has_only_verified_off_authority(self):
        with tempfile.TemporaryDirectory() as tmp:
            live = live_state()
            manager = FakeManager(live)
            app = FakeApp(manager)
            observer = HandsOffMixObserver(
                app,
                manager,
                state_file=f"{tmp}/observer.json",
                poll_s=3600,
            )
            observer.analyzer = AlwaysDeltaAnalyzer()
            await observer.start(preview_from_live(live), mode=LiveMixObserverMode.DELTA_THEN_OFF)
            set_source_report(manager, _iso(1.0))

            await observer.observe_once()
            self.assertIsNotNone(observer.finish_hold_started_at_s)
            self.assertEqual(manager.off_calls, 0)

            observer.finish_hold_started_at_s = time.time() - 2 * 3600.0 - 1.0
            set_source_report(manager, _iso(2.0))
            await observer.observe_once()

            self.assertEqual(manager.off_calls, 1)
            self.assertEqual(observer.state, LiveMixObserverState.COMPLETED)
            self.assertEqual(manager.guard.live["switch"], "off")
            self.assertEqual(manager.guard.live["set_voltage"], 16.55)
            self.assertEqual(manager.guard.live["set_current"], 1.0)

    async def test_off_pending_survives_runtime_error_without_losing_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = FakeManager(live_state())
            observer = HandsOffMixObserver(
                FakeApp(manager), manager, state_file=f"{tmp}/observer.json", poll_s=0.01
            )
            observer.state = LiveMixObserverState.OFF_PENDING
            attempts = []

            async def flaky_observe():
                attempts.append(observer.last_status)
                if len(attempts) == 1:
                    raise RuntimeError("transient simulated IO fault")
                self.assertIn("OFF_PENDING runtime error", observer.last_status)
                observer.state = LiveMixObserverState.COMPLETED

            observer.observe_once = flaky_observe
            await asyncio.wait_for(observer._run(), timeout=2.0)
            self.assertEqual(len(attempts), 2)
            self.assertEqual(observer.state, LiveMixObserverState.COMPLETED)
            self.assertEqual(manager.off_calls, 0)

    async def test_off_pending_cancel_records_durable_interruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = f"{tmp}/observer.json"
            manager = FakeManager(live_state())
            observer = HandsOffMixObserver(
                FakeApp(manager), manager, state_file=path, poll_s=0.01
            )
            observer.state = LiveMixObserverState.OFF_PENDING

            async def interrupted():
                raise asyncio.CancelledError()

            observer.observe_once = interrupted
            with self.assertRaises(asyncio.CancelledError):
                await observer._run()
            self.assertTrue(observer.off_pending)
            self.assertEqual(manager.off_calls, 0)
            with open(path, encoding="utf-8") as stream:
                saved = json.load(stream)
            self.assertEqual(saved["state"], "off_pending")
            self.assertIn("task cancelled", saved["last_status"])
    async def test_false_off_receipt_cannot_complete_or_notify(self):
        with tempfile.TemporaryDirectory() as tmp:
            live = live_state()
            manager = FakeManager(live)
            app = FakeApp(manager)
            observer = HandsOffMixObserver(
                app, manager, state_file=f"{tmp}/observer.json", poll_s=3600
            )
            manager.unconfirmed_off = True
            observer.state = LiveMixObserverState.OFF_PENDING
            result = await observer._finish_verified_off()
            self.assertFalse(result)
            self.assertEqual(observer.state, LiveMixObserverState.OFF_PENDING)
            self.assertEqual(manager.guard.live["switch"], "on")
            self.assertEqual(manager.off_calls, 1)
            self.assertIn("confirmation unavailable", observer.last_status)
            self.assertEqual(app.notices, [])
            with open(observer.state_file, encoding="utf-8") as stream:
                self.assertEqual(json.load(stream)["state"], "off_pending")

    async def test_unconfirmed_final_off_persists_and_retries_after_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_file = f"{tmp}/observer.json"
            live = live_state()
            manager = FakeManager(live)
            app = FakeApp(manager)
            observer = HandsOffMixObserver(app, manager, state_file=state_file, poll_s=3600)
            observer.analyzer = AlwaysDeltaAnalyzer()
            await observer.start(preview_from_live(live), mode=LiveMixObserverMode.DELTA_THEN_OFF)
            set_source_report(manager, _iso(1.0))
            await observer.observe_once()
            observer.finish_hold_started_at_s = time.time() - 2 * 3600.0 - 1.0
            manager.fail_off = True
            set_source_report(manager, _iso(2.0))

            await observer.observe_once()

            self.assertEqual(observer.state, LiveMixObserverState.OFF_PENDING)
            self.assertEqual(manager.off_calls, 1)
            with open(state_file, "r", encoding="utf-8") as handle:
                self.assertEqual(json.load(handle)["state"], "off_pending")

            task = observer._task
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            restored = HandsOffMixObserver(app, manager, state_file=state_file, poll_s=3600)
            self.assertTrue(restored.off_pending)
            self.assertTrue(restored.actuator_authority)

            manager.fail_off = False
            self.assertTrue(await restored.recover_startup())
            self.assertEqual(restored.state, LiveMixObserverState.COMPLETED)
            self.assertEqual(manager.off_calls, 2)
            self.assertEqual(manager.guard.live["switch"], "off")

    async def test_process_restart_never_resumes_future_off_authority(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_file = f"{tmp}/observer.json"
            live = live_state()
            manager = FakeManager(live)
            app = FakeApp(manager)
            observer = HandsOffMixObserver(app, manager, state_file=state_file, poll_s=3600)
            await observer.start(preview_from_live(live), mode=LiveMixObserverMode.DELTA_THEN_OFF)
            task = observer._task
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

            restored = HandsOffMixObserver(app, manager, state_file=state_file, poll_s=3600)
            self.assertEqual(restored.state, LiveMixObserverState.INTERRUPTED)
            self.assertFalse(restored.active)
            self.assertFalse(restored.actuator_authority)
            self.assertEqual(manager.off_calls, 0)

            with open(state_file, "r", encoding="utf-8") as handle:
                self.assertEqual(json.load(handle)["state"], "interrupted")


if __name__ == "__main__":
    unittest.main()
