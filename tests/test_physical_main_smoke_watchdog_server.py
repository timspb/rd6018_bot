RD6018_TEST_TIER = "software"
RD6018_TEST_PLATFORM = "posix"

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

if os.name == "posix":
    from tools.physical_main_smoke_watchdog_server import run_one_client


def proof(ok=True):
    return SimpleNamespace(ha_off=ok, native_off=ok,
                           protection_normal=ok, lease_disarmed=ok)


@unittest.skipUnless(os.name == "posix", "POSIX AF_UNIX watchdog server")
class DetachedOneShotTests(unittest.IsolatedAsyncioTestCase):
    async def case(self, payload, *, timeout=0.1, stop=None):
        events = []
        completed = asyncio.Event()
        stop = stop or AsyncMock(return_value=proof())
        async def handler(reader, writer):
            try:
                events.append(await run_one_client(reader, writer, stop=stop,
                             credentials=lambda w: (123, 456, 789)))
            except Exception as exc:
                events.append(("ERROR", type(exc).__name__))
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except ConnectionError:
                    pass
                finally:
                    completed.set()

        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "smoke.sock")
            server = await asyncio.start_unix_server(handler, path=path)
            try:
                with patch("tools.physical_main_smoke_watchdog_server.HOLD_DEADLINE_S", timeout):
                    reader, writer = await asyncio.open_unix_connection(path)
                    writer.write(b"ARM\n")
                    await writer.drain()
                    ready = await asyncio.wait_for(reader.readline(), 2)
                    if payload is not None and ready == b"READY\n":
                        writer.write(payload)
                        await writer.drain()
                    if payload is None:
                        writer.close()
                    result = await asyncio.wait_for(reader.readline(), 2)
                    if payload is not None:
                        writer.close()
                    await writer.wait_closed()
                    await asyncio.wait_for(completed.wait(), 2)
            finally:
                server.close()
                await server.wait_closed()
        return ready, result, events, stop

    async def test_reset_during_ready_still_requests_off(self):
        reader = asyncio.StreamReader()
        reader.feed_data(b"ARM\n")
        writer = SimpleNamespace(write=lambda data: None,
                                 drain=AsyncMock(side_effect=ConnectionResetError))
        stop = AsyncMock(return_value=proof())
        result = await run_one_client(reader, writer, stop=stop,
                                      credentials=lambda w: (123, 456, 789))
        self.assertEqual(result, ("owner_lost", True))
        self.assertEqual(stop.await_count, 2)

    async def test_normal_finish_proves_off_twice(self):
        ready, result, events, stop = await self.case(b"FINISHED\n")
        self.assertEqual(ready, b"READY\n")
        self.assertEqual(result, b"STOP_RESULT finished 1\n")
        self.assertEqual(events, [("finished", True)])
        self.assertEqual(stop.await_count, 2)

    async def test_owner_dies_after_arm_still_proves_off(self):
        ready, result, events, stop = await self.case(None)
        self.assertEqual(ready, b"READY\n")
        self.assertEqual(stop.await_count, 2)
        self.assertEqual(events, [("owner_lost", True)])

    async def test_timeout_still_proves_off(self):
        ready, result, events, stop = await self.case(b"", timeout=0.025)
        self.assertEqual(result, b"STOP_RESULT deadline 1\n")
        self.assertEqual(stop.await_count, 2)

    async def test_failed_initial_off_cannot_arm(self):
        ready, result, events, stop = await self.case(b"FINISHED\n", stop=AsyncMock(return_value=proof(False)))
        self.assertEqual(ready, b"")
        self.assertEqual(events, [("ERROR", "RuntimeError")])
        self.assertEqual(stop.await_count, 1)

    async def test_failed_final_off_is_fail(self):
        stop = AsyncMock(side_effect=[proof(), proof(False)])
        ready, result, events, stop = await self.case(b"FINISHED\n", stop=stop)
        self.assertEqual(result, b"STOP_RESULT finished 0\n")
        self.assertEqual(events, [("finished", False)])


if __name__ == "__main__":
    unittest.main()
