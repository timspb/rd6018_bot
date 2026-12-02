"""D34 read-only projection of the EXISTING recipe journal and runner state.

No new store or execution authority. This projection does not inspect hardware;
a recipe OFF receipt is NOT proof of current R18 OFF, full SOC, or fitness.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from .recipe_library import RecipeLibrary
from .recipe_runner_store import load_runner


MAX_JOURNAL_BYTES = 16 * 1024 * 1024
MAX_JOURNAL_RECORDS = 100000
MAX_RUNNER_BYTES = 128 * 1024
SESSION_PATTERN = re.compile(r"[A-Za-z0-9:_-]{1,120}\Z")


def inspect_recipe_run(library: RecipeLibrary, session_id: str, *, history_limit: int = 500) -> dict[str, Any]:
    """Observe one exact session; STOP_REQUESTED is never physical OFF confirmation."""
    if (type(session_id) is not str or SESSION_PATTERN.fullmatch(session_id) is None
            or type(history_limit) is not int or not 1 <= history_limit <= 1000):
        raise ValueError("invalid session or history bound")
    directory = library.root / "_runs" / session_id.replace(":", "_")
    journal = directory / "events.jsonl"
    runner = directory / "runner.json"
    if any(p.is_symlink() for p in (library.root, directory, journal, runner)):
        raise ValueError("unsafe recipe run path")
    events: list[dict[str, Any]] = []
    if journal.exists():
        if not journal.is_file() or journal.stat().st_size > MAX_JOURNAL_BYTES:
            raise ValueError("invalid or oversized run journal")
        with journal.open(encoding="utf-8") as handle:
            for index, line in enumerate(handle):
                if index >= MAX_JOURNAL_RECORDS:
                    raise ValueError("run journal record limit exceeded")
                if not line.strip():
                    continue
                entry = json.loads(line)
                if (type(entry) is not dict or entry.get("session") != session_id
                        or type(entry.get("recipe")) is not str
                        or type(entry.get("version")) is not int
                        or type(entry.get("digest")) is not str):
                    raise ValueError("run journal identity malformed")
                if events and any(entry.get(k) != events[0].get(k)
                                  for k in ("session", "recipe", "version", "digest")):
                    raise ValueError("run journal changed recipe identity")
                events.append(entry)

    state = None
    state_status = "NOT_FOUND"
    if runner.exists():
        if not runner.is_file() or runner.stat().st_size > MAX_RUNNER_BYTES:
            raise ValueError("invalid or oversized runner snapshot")
        if not events:
            state_status = "RUNNER_WITHOUT_JOURNAL"
        else:
            identity = events[0]
            recipe = library.load(identity["recipe"], identity["version"])
            if recipe.digest != identity["digest"]:
                raise ValueError("run revision differs from immutable library")
            state = load_runner(runner, recipe)
            state_status = "BOUND"

    # No journal-to-runner cross-validation = no positive terminal claim.
    latest = events[-1] if events else None
    event_types = [entry["event"] for entry in events]
    if "STOP_REQUESTED" in event_types:
        status = "STOP_REQUESTED"
    elif state is None and not events:
        status = "NOT_FOUND" if state_status == "NOT_FOUND" else "RECONCILE"
    elif state is None:
        status = "RECONCILE"
    elif state.pending is not None:
        status = "RECONCILE_PENDING_ACTION"
    elif "INTERRUPTED" in event_types or "UNVERIFIED" in event_types:
        status = "RECONCILE"
    elif state.completed and latest and latest.get("event") == "COMPLETE":
        status = "RECIPE_TERMINAL_VERIFIED"
    elif state.completed:
        # Legacy runner may have completed before COMPLETE journal was added.
        status = "TERMINAL_LEDGER_INCOMPLETE"
    else:
        status = "RUNNING"

    return {
        "session": session_id, "status": status, "state_source": state_status,
        "recipe_id": events[0]["recipe"] if events else None,
        "version": events[0]["version"] if events else None,
        "digest": events[0]["digest"] if events else None,
        "runner_completed": state.completed if state is not None else None,
        "runner_pending": state.pending is not None if state is not None else None,
        "last_event": latest, "event_count": len(events),
        "events": events[-history_limit:],
        "history_truncated": len(events) > history_limit,
        "chemical_goal_qualified": False,
        "current_physical_output_off_verified": False,
        "physical_start_authorized": False,
    }


__all__ = ["inspect_recipe_run"]
