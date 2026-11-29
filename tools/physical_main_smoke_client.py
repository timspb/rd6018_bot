"""Single fixed-op native MAIN smoke client, no actuator parameter surface."""
from __future__ import annotations
import argparse
import json
import socket

SOCKET = "/run/rd6018-bot-physical-test-control.sock"
REQUEST = {"op": "main_smoke_1a"}


def run(path: str = SOCKET) -> dict:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
        channel.settimeout(100.0)
        channel.connect(path)
        channel.sendall((json.dumps(REQUEST, separators=(",", ":")) + "\n").encode())
        payload = b""
        while not payload.endswith(b"\n"):
            chunk = channel.recv(4096)
            if not chunk:
                raise RuntimeError("physical test control closed without complete response")
            payload += chunk
            if len(payload) > 65536:
                raise RuntimeError("physical test response exceeds bound")
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise RuntimeError("invalid physical test response")
    return value


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        parser.error("explicit --execute required")
    result = run()
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if result.get("ok") is not True:
        raise SystemExit(1)
