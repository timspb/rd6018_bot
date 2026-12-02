#!/usr/bin/env python3
"""D34: authenticated operator-side recipe exchange over existing libraries.

Run by the already-authorized local/remote operator in the bot checkout.
No HTTP service, no hardware control, no duplicate executor or mutable
session. The existing bot START owner rechecks model/lease/identity.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import MAX_MANUAL_VOLTAGE
from runtime.safety.variables import MAX_STAGE_CURRENT_A
from runtime.charge.programs.recipe_schema import ACTIONS, CONDITIONS, MAX_STEPS
from runtime.charge.programs.recipe_library import RecipeLibrary
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.recipe_studio_import import (
    inspect_step_document, publish_step_document,
    inspect_native_document, publish_native_document,
)
from runtime.charge.programs.recipe_studio_history import load_document
from runtime.charge.programs.recipe_studio_native_catalog import native_studio_catalog
from runtime.charge.programs.recipe_catalog import RecipeCatalog
from application.start_recipe_selection import select_user_recipe_for_start


def _json_file(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle, parse_constant=lambda value: (_ for _ in ()).throw(
            ValueError("nonfinite JSON value: " + value)))


def _libraries(root: Path):
    if not root.is_dir():
        raise ValueError("explicit existing library root required")
    # --library-root is exactly the BOT state/user_recipes path. Native is a sibling.
    return (RecipeLibrary(root, max_voltage_v=float(MAX_MANUAL_VOLTAGE),
                          max_current_a=float(MAX_STAGE_CURRENT_A.default)),
            NativeRecipeDraftLibrary(root.parent / "native_recipe_drafts"))


def _capabilities():
    return {
        "status": "AVAILABLE", "schema": "rd6018.research_recipe_exchange.v1",
        "step": {
            "actions": sorted(ACTIONS), "conditions": sorted(CONDITIONS) + ["after_seconds"],
            "max_steps": MAX_STEPS, "one_predicate_per_step": True,
            "sensor_predicate_requires_timeout": True,
            "max_voltage_v": float(MAX_MANUAL_VOLTAGE),
            "max_current_a": float(MAX_STAGE_CURRENT_A.default),
            "start_requires_first_set": True,
            "mixed_load": "DRAFT_ONLY_PENDING_BW600_HARDWARE",
            "bounded_cycle": "UNSUPPORTED_IN_EXECUTABLE_SCHEMA",
        },
        "native": native_studio_catalog(),
        "selection": "existing START owner; battery/model limits rechecked",
        "physical_start_authorized": False,
    }


def _preview(library, name, version):
    recipe = select_user_recipe_for_start(
        catalog=RecipeCatalog(library), recipe_id=name, version=version)
    return {
        "status": "PREPARED_FOR_OWNER_PREFLIGHT", "id": recipe.recipe_id,
        "version": recipe.version, "digest": recipe.digest,
        "initial_set": dict(recipe.steps[0]["params"]),
        "step_count": len(recipe.steps),
        "remaining_gates": ["battery/profile envelope", "operator START",
                            "fresh source and edge lease", "original ExecutionPort"],
        "physical_start_authorized": False,
    }


def _run_history(root: Path, session_id: str):
    if not isinstance(session_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", session_id):
        raise ValueError("invalid session id")
    path = root / "_runs" / session_id / "events.jsonl"
    if not path.is_file():
        return {"session": session_id, "status": "NOT_FOUND", "events": []}
    from runtime.charge.programs.recipe_journal import read_events
    events = read_events(path)
    if any(entry.get("session", "").replace(":", "_") != session_id for entry in events):
        raise ValueError("journal session identity mismatch")
    # Existing immutable chronological receipts are the source of truth.
    return {"session": session_id, "status": "FOUND", "events": events[-500:],
            "event_count": len(events), "truncated": len(events) > 500}


def execute(args):
    action = args.action
    if action == "capabilities":
        return _capabilities()
    root = args.library_root.resolve(strict=True)
    lib, native = _libraries(root)
    if action in ("history", "status", "result"):
        history = _run_history(root, args.session_id)
        if action == "history":
            return {**history, "physical_start_authorized": False}
        events = history["events"]
        last = events[-1] if events else None
        terminal = last is not None and last.get("event") in (
            "COMPLETE", "INTERRUPTED", "STOP_REQUESTED")
        outcome = ("COMPLETE" if last and last.get("event") == "COMPLETE"
                   else "STOPPED" if terminal else "UNKNOWN")
        return {"session": args.session_id, "status": outcome,
                "last_event": last, "event_count": history.get("event_count", 0),
                "history_available": history["status"] == "FOUND",
                "chemical_goal_qualified": False,
                "physical_start_authorized": False}
    if action in ("validate", "publish"):
        document = _json_file(args.file)
        is_native = args.kind == "native"
        if is_native:
            reviewed = inspect_native_document(document)
            identity = (reviewed.name, reviewed.version)
            target = native
            if action == "publish":
                try:
                    reviewed = publish_native_document(target, document)
                    status = "PUBLISHED"
                except (FileExistsError, ValueError):
                    if target.load(*identity).as_document() != reviewed.draft.as_document():
                        raise ValueError("published version differs from submitted document")
                    status = "ALREADY_PUBLISHED"
                readback = target.load(*identity)
                if readback != reviewed.draft:
                    raise ValueError("native readback mismatch")
            else:
                status = "VALIDATED"
            return {"status": status, "kind": "native", "name": identity[0],
                    "version": identity[1],
                    "base_recipe_id": reviewed.draft.base_recipe_id,
                    "physical_start_authorized": False}
        reviewed = inspect_step_document(
            document, max_voltage_v=lib.max_voltage_v,
            max_current_a=lib.max_current_a)
        recipe = reviewed.recipe
        if action == "publish":
            try:
                publish_step_document(lib, document)
                status = "PUBLISHED"
            except (FileExistsError, ValueError):
                if lib.load(recipe.recipe_id, recipe.version).digest != recipe.digest:
                    raise ValueError("published version differs from submitted document")
                status = "ALREADY_PUBLISHED"
            if lib.load(recipe.recipe_id, recipe.version).digest != recipe.digest:
                raise ValueError("step readback mismatch")
        else:
            status = "VALIDATED"
        return {"status": status, "kind": "step", "id": recipe.recipe_id,
                "version": recipe.version, "digest": recipe.digest,
                "start_eligible_structure": reviewed.start_eligible,
                "warnings": list(reviewed.warnings),
                "physical_start_authorized": False}
    if action == "readback":
        target = native if args.kind == "native" else lib
        doc = load_document(target, args.kind, args.recipe_id, args.version)
        summary = {"status": "READBACK", "kind": args.kind, "document": doc,
                   "physical_start_authorized": False}
        if args.kind == "step":
            summary["digest"] = lib.load(args.recipe_id, args.version).digest
            summary["archived"] = (lib.root / args.recipe_id / ".archived").exists()
        return summary
    if action == "prepare":
        return _preview(lib, args.recipe_id, args.version)
    if action == "simulate":
        recipe = select_user_recipe_for_start(
            catalog=RecipeCatalog(lib), recipe_id=args.recipe_id, version=args.version)
        from tools.rd6018_recipe_scenario import simulate_recipe
        result = asyncio.run(simulate_recipe(
            recipe, horizon_s=args.horizon_s, tick_s=args.tick_s))
        return {"status": "SIMULATED", "id": recipe.recipe_id,
                "version": recipe.version, "digest": recipe.digest,
                "completed": result["completed"], "reason": result["reason"],
                "end_at_s": result["end_at_s"], "events": result["events"],
                "physical_actuation": False, "physical_start_authorized": False}
    raise ValueError("unsupported operation")


def run(argv=None):
    parser = argparse.ArgumentParser(description="D34 canonical recipe exchange (no actuation)")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("capabilities")
    for action in ("validate", "publish", "readback", "prepare",
                   "simulate", "status", "history", "result"):
        cmd = commands.add_parser(action)
        cmd.add_argument("--library-root", required=True, type=Path)
        if action in ("validate", "publish"):
            cmd.add_argument("--kind", choices=("step", "native"), default="step")
            cmd.add_argument("--file", type=Path, required=True)
        if action == "readback":
            cmd.add_argument("--kind", choices=("step", "native"), default="step")
        if action in ("readback", "prepare", "simulate"):
            cmd.add_argument("--id", dest="recipe_id", required=True)
            cmd.add_argument("--version", type=int, required=True)
        if action == "simulate":
            cmd.add_argument("--horizon-s", type=int, default=120)
            cmd.add_argument("--tick-s", type=int, default=2)
        if action in ("status", "history", "result"):
            cmd.add_argument("--session-id", required=True)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(execute(args), ensure_ascii=False, allow_nan=False, sort_keys=True))
        return 0
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(json.dumps({"status": "REJECTED", "reason": str(exc)},
                         ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(run())
