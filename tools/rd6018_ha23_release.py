#!/usr/bin/env python3
"""Stage or compare the complete canonical HA source; never perform OTA."""
from __future__ import annotations

import argparse
from pathlib import Path

FILES = (
    "rd6018.yaml",
    "packages/rd6018_safety_lease.yaml",
    "packages/rd6018_finish_watchdog.yaml",
    "packages/rd6018_telemetry_v2.yaml",
    "packages/rd6018_intrinsic_safety.yaml",
    "packages/rd6018_live_adoption.yaml",
    "components/rd6018_output_owner/__init__.py",
    "components/rd6018_output_owner/switch.py",
    "components/rd6018_output_owner/output_owner.h",
    "components/rd6018_output_owner/output_owner.cpp",
)


def source_files(root: Path) -> dict[str, bytes]:
    files = {name: (root / name).read_bytes() for name in FILES}
    target = files["rd6018.yaml"].decode("utf-8")
    for marker in ('version: "2.4-finish-watchdog-candidate"',
                   'min_version: "2026.9.1"',
                   'action: rd6018_output_command',
                   'action: rd6018_finish_watchdog_arm',
                   'action: rd6018_finish_watchdog_clear',
                   'action: rd6018_finish_watchdog_recover',
                   'path: components'):
        if marker not in target:
            raise ValueError(f"Canonical source missing {marker}")
    for name in FILES[1:6]:
        if f"!include {name}" not in target:
            raise ValueError(f"Unreferenced package: {name}")
    return files


def verify(source: Path, target: Path) -> None:
    expected = source_files(source)
    for name, content in expected.items():
        actual = (target / name).read_bytes()
        # Git Windows checkouts may use CRLF; compare source text canonically.
        if actual.replace(b"\r\n", b"\n") != content.replace(b"\r\n", b"\n"):
            raise ValueError(f"Source differs: {name}")


def stage(source: Path, target: Path) -> None:
    files = source_files(source)
    target.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.replace(b"\r\n", b"\n"))
    verify(source, target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("stage", "verify"))
    parser.add_argument("--source", type=Path, default=Path("esphome"))
    parser.add_argument("--target", type=Path, required=True)
    args = parser.parse_args()
    (stage if args.action == "stage" else verify)(args.source, args.target)
    print(f"{args.action}: {len(FILES)} source files; no secrets or OTA")


if __name__ == "__main__":
    main()
