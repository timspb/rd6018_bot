"""D169 link-loss grace: no physical command and no invented terminal OFF."""
import tempfile,unittest,time
from unittest.mock import patch
from rd_live_adoption import HandsOffMixObserver,LiveMixObserverMode,LiveMixObserverState
from test_rd_live_adoption import FakeApp,FakeManager,live_state,preview_from_live,set_source_report,_iso

class D169GraceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.manager=FakeManager(live_state(source_ts=_iso(-3)))
        self.app=FakeApp(self.manager)
        self.observer=HandsOffMixObserver(self.app,self.manager,
             state_file=self.temp.name+"/observer.json",poll_s=3600)
        with patch.object(self.observer,"_run",return_value=None):
            await self.observer.start(preview_from_live(self.manager.guard.live),
                                      mode=LiveMixObserverMode.DELTA_THEN_OFF)
        self.app.notices.clear()

    async def test_unknown_switch_waits_not_completes(self):
        self.manager.guard.live["switch"]="unavailable"
        await self.observer.observe_once()
        self.assertEqual(self.observer.state,LiveMixObserverState.ACTIVE)
        self.assertIn("communication grace",self.observer.last_status)
        self.assertEqual(self.manager.off_calls,0)

    async def test_exception_from_ha_waits_without_off(self):
        async def lost():
            raise ConnectionError("transient ESP disconnect")
        self.manager.guard._raw_live=lost
        await self.observer.observe_once()
        self.assertEqual(self.observer.state,LiveMixObserverState.ACTIVE)
        self.assertEqual(self.manager.off_calls,0)
        self.assertEqual(len(self.app.notices),1)

    async def test_ten_minutes_expires_to_interrupted_not_off(self):
        self.manager.guard.live["switch"]="unknown"
        await self.observer.observe_once()
        self.observer._link_unavailable_since_s=time.monotonic()-601
        await self.observer.observe_once()
        self.assertEqual(self.observer.state,LiveMixObserverState.INTERRUPTED)
        self.assertIsNone(self.observer.finish_hold_started_at_s)
        self.assertEqual(self.manager.off_calls,0)
        self.assertEqual(len(self.app.notices),2)

    async def test_recovery_resets_old_hold_and_needs_fresh_delta(self):
        self.manager.guard.live["switch"]="unavailable"
        self.observer.finish_hold_started_at_s=time.time()-7100
        await self.observer.observe_once()
        self.manager.guard.live["switch"]="on"
        set_source_report(self.manager,_iso(-1))
        await self.observer.observe_once()
        self.assertEqual(self.observer.state,LiveMixObserverState.ACTIVE)
        self.assertIsNone(self.observer.finish_hold_started_at_s)
        self.assertIsNone(self.observer._link_unavailable_since_s)
        self.assertEqual(self.manager.off_calls,0)
        self.assertIn("fresh Delta epoch",self.observer.last_status)

    async def test_known_off_does_not_wait_600_seconds(self):
        self.manager.guard.live["switch"]="unavailable"
        await self.observer.observe_once()
        self.manager.guard.live["switch"]="off"
        await self.observer.observe_once()
        self.assertEqual(self.observer.state,LiveMixObserverState.COMPLETED)
        self.assertEqual(self.manager.off_calls,0)

    async def test_stale_ha_report_starts_grace(self):
        set_source_report(self.manager,_iso(-250))
        await self.observer.observe_once()
        self.assertEqual(self.observer.state,LiveMixObserverState.ACTIVE)
        self.assertIn("source report unavailable or stale",self.observer.last_status)
        self.assertEqual(self.manager.off_calls,0)
