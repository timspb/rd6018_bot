"""One-shot, independent systemd stop owner for the 1A MAIN physical smoke.

Installed ONLY as a distinct root-owned systemd unit. Only OFF commands are
available. Client remains the installed rd6018 bot and connects over AF_UNIX.
"""
from __future__ import annotations

import asyncio
import os
import pwd
import grp
import socket
import struct
import subprocess
import sys
from pathlib import Path

from tools.physical_main_smoke_watchdog import (
    _hardware_stop, _require_independent_cgroup, _verified,
)

SOCKET = Path("/run/rd6018-main-smoke/acceptance.sock")
HOLD_DEADLINE_S = 60.0
ARM_TIMEOUT_S = 20.0


def _peer_credentials(writer: asyncio.StreamWriter) -> tuple[int, int, int]:
    sock = writer.get_extra_info("socket")
    if sock is None or not hasattr(socket, "SO_PEERCRED"):
        raise RuntimeError("AF_UNIX peer credentials unavailable")
    pid, uid, gid = struct.unpack("3i", sock.getsockopt(
        socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
    expected_uid = pwd.getpwnam("rd6018").pw_uid
    if uid != expected_uid or pid <= 1:
        raise RuntimeError("client must be the installed rd6018 service user")
    owner = subprocess.run(
        ["/usr/bin/systemctl", "show", "--value", "--property=MainPID", "rd6018-bot.service"],
        capture_output=True, text=True, timeout=4.0, check=True,
    )
    if not owner.stdout.strip().isdecimal() or int(owner.stdout.strip()) != pid:
        raise RuntimeError("AF_UNIX peer is not production rd6018-bot MainPID")
    _require_independent_cgroup(pid)
    return pid, uid, gid


async def run_one_client(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    *,
    stop=_hardware_stop,
    credentials=_peer_credentials,
) -> tuple[str, bool]:
    """No READY before identity/cgroup and actual independent OFF proof."""
    credentials(writer)
    line = await asyncio.wait_for(reader.readline(), timeout=ARM_TIMEOUT_S)
    if line != b"ARM\n":
        raise RuntimeError("unexpected acceptance handshake")
    initial = await asyncio.wait_for(stop(), timeout=ARM_TIMEOUT_S)
    if not _verified(initial):
        raise RuntimeError("initial independent OFF not proven")
    # Once READY can reach the owner, every exit must attempt independent OFF,
    # including a connection reset during READY delivery or during the hold.
    try:
        writer.write(b"READY\n")
        await writer.drain()
        line = await asyncio.wait_for(reader.readline(), timeout=HOLD_DEADLINE_S)
        reason = "finished" if line == b"FINISHED\n" else (
            "owner_lost" if line == b"" else "invalid_signal")
    except asyncio.TimeoutError:
        reason = "deadline"
    except ConnectionError:
        reason = "owner_lost"
    finally:
        final = await asyncio.wait_for(stop(), timeout=ARM_TIMEOUT_S)
    ok = _verified(final)
    try:
        writer.write(("STOP_RESULT " + reason + " " + str(int(ok)) + "\n").encode())
        await writer.drain()
    except ConnectionError:
        pass
    return reason, ok


async def run_server(*, path: Path = SOCKET, stop=_hardware_stop) -> int:
    if os.geteuid() != 0:
        raise RuntimeError("independent acceptance watchdog requires root")
    directory = path.parent
    if not directory.is_dir() or directory.is_symlink():
        raise RuntimeError("systemd RuntimeDirectory missing or unsafe")
    if path.exists() or path.is_symlink():
        raise RuntimeError("stale socket present: service activation denied")
    result = asyncio.get_running_loop().create_future()

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            reason, ok = await run_one_client(reader, writer, stop=stop)
            if not result.done():
                result.set_result((reason, ok))
        except BaseException as exc:
            try:
                # A failed handshake/connection is still a stop-only transaction.
                await asyncio.wait_for(stop(), timeout=ARM_TIMEOUT_S)
            except BaseException:
                pass
            try:
                writer.write(b"DENIED\n")
                await writer.drain()
            except BaseException:
                pass
            if not result.done():
                result.set_result(("error:" + type(exc).__name__, False))
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except BaseException:
                pass

    server = await asyncio.start_unix_server(handle, path=str(path))
    os.chown(path, 0, grp.getgrnam("rd6018").gr_gid)
    os.chmod(path, 0o660)
    try:
        reason, ok = await result
        print(f"MAIN_SMOKE_RESULT reason={reason} off={int(ok)}", flush=True)
        return 0 if ok else 1
    finally:
        server.close()
        await server.wait_closed()
        path.unlink(missing_ok=True)


def main() -> int:
    return asyncio.run(run_server())


if __name__ == "__main__":
    raise SystemExit(main())
