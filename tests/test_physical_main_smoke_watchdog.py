RD6018_TEST_TIER = "software"
RD6018_TEST_PLATFORM = "posix"

import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from tools.physical_main_smoke_watchdog import _wait_for_owner, run_monitor


def proof(ok=True):
    return SimpleNamespace(
        ha_off=ok, native_off=ok,
        protection_normal=ok, lease_disarmed=ok,
    )


class StopOnlyWatchdogTests(unittest.IsolatedAsyncioTestCase):
    async def test_parent_lost_still_requests_independent_off(self):
        stop = AsyncMock(return_value=proof())
        ready = Mock()
        with patch("tools.physical_main_smoke_watchdog._wait_for_owner", return_value="owner_lost"):
            reason, safe = await run_monitor(stop=stop, deadline_s=1, ready=ready)
        self.assertEqual((reason, safe), ("owner_lost", True))
        self.assertEqual(stop.await_count, 2)
        ready.assert_called_once()

    async def test_expired_deadline_still_requests_independent_off(self):
        stop = AsyncMock(return_value=proof())
        with patch("tools.physical_main_smoke_watchdog._wait_for_owner", return_value="deadline"):
            reason, safe = await run_monitor(stop=stop, deadline_s=1)
        self.assertEqual((reason, safe), ("deadline", True))
        self.assertEqual(stop.await_count, 2)

    async def test_unconfirmed_initial_off_never_arms(self):
        stop = AsyncMock(return_value=proof(False))
        ready = Mock()
        result = await run_monitor(stop=stop, ready=ready)
        self.assertEqual(result, ("initial_off_unconfirmed", False))
        stop.assert_awaited_once()
        ready.assert_not_called()

    async def test_poststop_failure_is_visible(self):
        stop = AsyncMock(side_effect=[proof(), proof(False)])
        with patch("tools.physical_main_smoke_watchdog._wait_for_owner", return_value="finished"):
            result = await run_monitor(stop=stop)
        self.assertEqual(result, ("finished", False))

    @unittest.skipUnless(os.name == "posix", "POSIX pipe select")
    async def test_real_pipe_parent_eof_wakes_watcher(self):
        r, w = os.pipe()
        os.close(w)
        with os.fdopen(r, "rb", buffering=0) as stream:
            reason = await asyncio.to_thread(_wait_for_owner, 1.0, stream)
        self.assertEqual(reason, "owner_lost")

    async def test_shared_service_cgroup_is_rejected(self):
        import tempfile
        from pathlib import Path
        from tools.physical_main_smoke_watchdog import _require_independent_cgroup
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            for pid in (54321, os.getpid()):
                directory = root / str(pid)
                directory.mkdir()
                (directory / "cgroup").write_text("0::/system.slice/rd6018-bot.service\n")
            with self.assertRaisesRegex(RuntimeError, "shares owner systemd cgroup"):
                _require_independent_cgroup(54321, proc_root=root)
            (root / str(os.getpid()) / "cgroup").write_text(
                "0::/system.slice/rd6018-main-smoke-stop.service\n")
            _require_independent_cgroup(54321, proc_root=root)

    @unittest.skipUnless(os.name == "posix", "POSIX pipe select")
    async def test_real_pipe_expiry_is_bounded(self):
        r, w = os.pipe()
        try:
            with os.fdopen(r, "rb", buffering=0) as stream:
                reason = await asyncio.to_thread(_wait_for_owner, 0.02, stream)
            self.assertEqual(reason, "deadline")
        finally:
            os.close(w)


if __name__ == "__main__":
    unittest.main()
