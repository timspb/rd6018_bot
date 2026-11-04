"""Read-only D144/D162/D166 lineage and installed preimage verification.

No network, service control, release write, or physical device action. A single
legacy D090 STARTED record is a historical anchor, not a current transaction.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from tools.node104_d090_transaction import inventory


def _file_bytes(root: Path, name: str) -> bytes:
    path = root / name
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing/unsafe release evidence: {name}")
    return path.read_bytes()


def _record(root: Path, name: str) -> dict:
    try:
        obj = json.loads(_file_bytes(root, name))
    except (ValueError, UnicodeError) as exc:
        raise ValueError(f"invalid release JSON: {name}") from exc
    if type(obj) is not dict:
        raise ValueError(f"release record not a mapping: {name}")
    return obj


def _canonical_digest(mapping: dict) -> str:
    return hashlib.sha256(
        json.dumps(mapping, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _bytecode_cache_only(path: str, record: dict) -> bool:
    parts = Path(path).parts
    if "__pycache__" not in parts:
        return False
    if record == {"directory": True, "mode": record.get("mode")}:
        return parts[-1] == "__pycache__"
    return path.endswith(".pyc") and "sha256" in record


def audit_release_lineage(root: Path, *, slots: tuple[str, ...] = ("d144", "d162", "d166")) -> dict:
    """Check immutable ledgers and live bytes; return hashes, not file contents."""
    if root.is_symlink() or not root.is_dir() or not slots:
        raise ValueError("unsafe/empty release audit root")
    if len(slots) != len(set(slots)) or any(
        len(s) != 4 or not s.startswith("d") or not s[1:].isdigit() for s in slots
    ):
        raise ValueError("invalid/duplicate transaction slot")
    legacy_bytes = _file_bytes(root, "D090_TRANSACTION.json")
    legacy = _record(root, "D090_TRANSACTION.json")
    if legacy.get("phase") != "STARTED" or "candidate_inventory" in legacy:
        raise ValueError("unexpected historical D090 evidence")
    legacy_digest = hashlib.sha256(legacy_bytes).hexdigest()

    releases = []
    latest = None
    for slot in slots:
        journal = _record(root, slot.upper() + "_TRANSACTION.json")
        identity = _record(root, slot.upper() + "_INSTALLED_RELEASE.json")
        claimed = journal.get("release_identity")
        if (journal.get("phase") != "COMMITTED" or
                journal.get("schema") != "D144_STATE_PRESERVING_V1" or
                journal.get("legacy_sha256") != legacy_digest or
                journal.get("backup") != slot + "-backup" or
                type(journal.get("transaction")) is not str or
                type(claimed) is not dict or
                claimed.get("schema") != "D144_RELEASE_IDENTITY_V1" or
                type(claimed.get("source_sha")) is not str or len(claimed["source_sha"]) != 40 or
                identity != {**claimed, "transaction": journal["transaction"]} or
                type(journal.get("candidate")) is not dict or
                any(type(journal["candidate"].get(x)) is not dict for x in ("app", "venv"))):
            raise ValueError(f"unverified/changed {slot} committed release")
        releases.append({"slot": slot, "source_sha": claimed["source_sha"], "phase": "COMMITTED"})
        latest = journal

    assert latest is not None
    results = {}
    for component in ("app", "venv"):
        current = inventory(root / component)
        baseline = latest["candidate"][component]
        missing = set(baseline) - set(current)
        changed = {key for key in set(current) & set(baseline) if current[key] != baseline[key]}
        extras = set(current) - set(baseline)
        non_cache = {key for key in extras if component != "app" or
                     not _bytecode_cache_only(key, current[key])}
        if missing or changed or non_cache:
            raise ValueError(
                f"{component} candidate drift: missing={len(missing)}, "
                f"changed={len(changed)}, unexpected={len(non_cache)}"
            )
        results[component] = {
            "expected_objects": len(baseline), "actual_objects": len(current),
            "additional_runtime_cache": len(extras),
            "live_inventory_sha256": _canonical_digest(current),
        }

    return {
        "schema_version": 1, "read_only": True,
        "legacy_d090": "STARTED_UNCHANGED",
        "legacy_d090_sha256": legacy_digest,
        "releases": releases, "active_installed_source_sha": releases[-1]["source_sha"],
        "installed": results, "safe_to_activate": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--slots", nargs="+", default=["d144", "d162", "d166"])
    args = parser.parse_args()
    print(json.dumps(audit_release_lineage(args.root, slots=tuple(args.slots)),
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
