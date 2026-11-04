"""D061 terminal report and journal, never issue real hardware commands."""
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from rd_live_adoption import (
    HandsOffMixObserver, LiveMixObserverMode, LiveMixObserverState,
)
from test_rd_live_adoption import FakeApp, FakeManager, live_state, preview_from_live
from charging_log import log_mix_observer_transition


class D168ObserverTerminalTests(unittest.IsolatedAsyncioTestCase):
    async def test_external_off_before_two_hours_notifies_and_journals_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager=FakeManager(live_state())
            app=FakeApp(manager)
            observer=HandsOffMixObserver(app, manager, state_file=tmp+"/mix.json",poll_s=3600)
            with patch("charging_log.log_mix_observer_transition") as journal:
                await observer.start(preview_from_live(manager.guard.live),mode=LiveMixObserverMode.DELTA_THEN_OFF)
                journal.reset_mock()
                observer.finish_hold_started_at_s=observer.started_at_s-1800
                manager.guard.live["switch"]="off"
                await observer.observe_once()
                self.assertEqual(observer.state,LiveMixObserverState.COMPLETED)
                self.assertEqual(observer.last_status,"Output became OFF externally")
                self.assertEqual(manager.off_calls,0)
                self.assertEqual(journal.call_count,1)
                self.assertEqual(journal.call_args.args[0],"MIX_OBSERVER_EXTERNAL_OFF")
                self.assertIn("hold_elapsed_s",journal.call_args.kwargs)
                self.assertEqual(len(app.notices),1)
                self.assertIn("досрочно",app.notices[0][0])
                self.assertIn("не выполнялся",app.notices[0][0])
                await observer.observe_once()
                self.assertEqual(len(app.notices),1)
                self.assertEqual(journal.call_count,1)

    async def test_verified_off_is_separate_terminal_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager=FakeManager(live_state())
            app=FakeApp(manager)
            observer=HandsOffMixObserver(app,manager,state_file=tmp+"/mix.json",poll_s=3600)
            with patch("charging_log.log_mix_observer_transition") as journal:
                await observer.start(preview_from_live(manager.guard.live),mode=LiveMixObserverMode.DELTA_THEN_OFF)
                journal.reset_mock()
                self.assertTrue(await observer._finish_verified_off())
                self.assertEqual(observer.state,LiveMixObserverState.COMPLETED)
                self.assertEqual(manager.off_calls,1)
                self.assertEqual(journal.call_args.args[0],"MIX_OBSERVER_VERIFIED_OFF")
                self.assertIn("Output подтверждён OFF",app.notices[-1][0])

    def test_journal_uses_existing_format_without_fake_readings(self):
        messages=[]
        logger=MagicMock()
        logger.info.side_effect=messages.append
        with patch("charging_log._ensure_logger",return_value=logger):
            log_mix_observer_transition(
                "MIX_OBSERVER_EXTERNAL_OFF",battery_id="Leoch_72Ah",
                mode="delta_then_off",reason="observed OFF",
                hold_elapsed_s=3692,
            )
        self.assertEqual(len(messages),1)
        self.assertIn("MIX_OBSERVER_EXTERNAL_OFF",messages[0])
        self.assertIn("hold_seconds=3692",messages[0])
        self.assertIn(" |     — |",messages[0])
        self.assertNotIn(" |  0.00 |  0.00 |",messages[0])
