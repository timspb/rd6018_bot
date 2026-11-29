"""Independent, OFF-only physical MAIN watchdog.

The observer is a separate session/process, armed *before* START. It never
enables RD Output or writes V/I. Failure of the owner or expiration triggers
the existing D061 independent HA+Native verified OFF adapter.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import select
import sys
import time

CONFIG_ROOT = "/opt/services/rd6018-bot/app/config"
DEADLINE_S = 60.0


def _require_independent_cgroup(owner_pid: int, *, proc_root="/proc") -> None:
    """POSIX session detachment is NOT systemd service-cgroup independence."""
    from pathlib import Path
    if owner_pid <= 1 or owner_pid == os.getpid():
        raise RuntimeError("invalid owner PID")
    root = Path(proc_root)
    owner = (root / str(owner_pid) / "cgroup").read_text().strip()
    observer = (root / str(os.getpid()) / "cgroup").read_text().strip()
    if not owner or not observer or owner == observer:
        raise RuntimeError("watchdog shares owner systemd cgroup; independent STOP unavailable")
    if (not owner.endswith("/rd6018-bot.service")
            or not observer.endswith("/rd6018-main-smoke-stop.service")):
        raise RuntimeError("watchdog/owner do not match pinned independent systemd units")



def _verified(proof: object) -> bool:
    return all(
        getattr(proof, key, False) is True
        for key in ("ha_off", "native_off", "protection_normal", "lease_disarmed")
    )


def _wait_for_owner(deadline_s: float, stream, *, monotonic=time.monotonic) -> str:
    end = monotonic() + deadline_s
    while True:
        remaining = end - monotonic()
        if remaining <= 0:
            return "deadline"
        ready, _, _ = select.select([stream], [], [], remaining)
        if not ready:
            return "deadline"
        data = stream.readline(256)
        if data == b"":
            return "owner_lost"
        if data == b"FINISHED\n":
            return "finished"
        return "invalid_owner_signal"


async def run_monitor(*, stop, deadline_s: float = DEADLINE_S, stream=None, ready=None) -> tuple[str, bool]:
    """Only report READY after the independent OFF adapter works once."""
    startup = await stop()
    if not _verified(startup):
        return "initial_off_unconfirmed", False
    if ready is not None:
        ready()
    reason = await asyncio.to_thread(
        _wait_for_owner, deadline_s, stream if stream is not None else sys.stdin.buffer
    )
    # All endings (even owner success) must prove OFF via independent adapter.
    proof = await stop()
    return reason, _verified(proof)


async def _hardware_stop():
    from tools.acceptance_guard.hardware_off import emergency_off
    return await emergency_off(config_root=CONFIG_ROOT, timeout_s=10.0)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", action="store_true")
    parser.add_argument("--owner-pid", type=int, required=True)
    args = parser.parse_args(argv)
    if not args.arm:
        return 78
    try:
        # Only the already-deployed node104 production config is accepted.
        if not os.path.isdir(CONFIG_ROOT):
            raise RuntimeError("node104 production config unavailable")
        _require_independent_cgroup(args.owner_pid)
        reason, off_proved = asyncio.run(run_monitor(
            stop=_hardware_stop,
            ready=lambda: (print("READY", flush=True)),
        ))
        print(f"STOP_RESULT {reason} {int(off_proved)}", flush=True)
        return 0 if off_proved else 1
    except BaseException as exc:
        print(f"MAIN smoke independent OFF failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
