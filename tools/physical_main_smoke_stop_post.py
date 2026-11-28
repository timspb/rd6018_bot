"""Independent final OFF for systemd ExecStopPost (success, crash or SIGKILL)."""
from __future__ import annotations
import asyncio
import os
import sys

from tools.physical_main_smoke_watchdog import _hardware_stop, _verified


def main() -> int:
    if os.geteuid() != 0:
        print("main-smoke ExecStopPost requires root", file=sys.stderr)
        return 1
    try:
        proof = asyncio.run(asyncio.wait_for(_hardware_stop(), timeout=12.0))
        if not _verified(proof):
            raise RuntimeError("physical Output OFF / lease disarm not independently proven")
        print("MAIN_SMOKE_EXECSTOPPOST_OFF_PROVED", flush=True)
        return 0
    except BaseException as exc:
        print(f"MAIN_SMOKE_EXECSTOPPOST_OFF_FAILED {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
