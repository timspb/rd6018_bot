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
from runtime.charge.programs.recipe_exchange_status import inspect_recipe_run
from runtime.charge.programs.recipe_exposure_plan import planned_exposure
from runtime.charge.programs.research_program_schema import (
    validate_research_program, _OPERATIONS,
)
from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from application.start_recipe_selection import select_user_recipe_for_start


MAX_DOCUMENT_BYTES = 256 * 1024


def _unique_pairs(pairs):
    document = {}
    for key, value in pairs:
        if key in document:
            raise ValueError("duplicate JSON key: " + key)
        document[key] = value
    return document


def _json_document(args):
    """Read bounded canonical JSON from a local file or agent-supplied stdin."""
    if args.stdin:
        data = sys.stdin.buffer.read(MAX_DOCUMENT_BYTES + 1)
    else:
        with args.file.open("rb") as handle:
            data = handle.read(MAX_DOCUMENT_BYTES + 1)
    if len(data) > MAX_DOCUMENT_BYTES:
        raise ValueError("recipe document exceeds 256 KiB")
    return json.loads(
        data.decode("utf-8-sig"), object_pairs_hook=_unique_pairs,
        parse_constant=lambda value: (_ for _ in ()).throw(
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
            "bounded_cycle": "SUPPORTED_BY_EXPLICIT_STEP_EXPANSION",
            "loop_count_runtime": "UNSUPPORTED",
            "repeat_pattern": "SET/OFF/WAIT, up to 128 total steps; existing recipe_cycle offers <=20",
            "measurements": ["voltage", "current", "temperature"],
            "manual_measurement_direct_predicates": False,
        },
        "native": native_studio_catalog(),
        "composite": {
            "stage_operations": sorted(_OPERATIONS),
            "max_stages": 64,
            "max_transitions": 1000,
            "max_visits_per_stage": 20,
            "conditions": ["all", "any", "hold_s", "slope_gte", "slope_lte",
                           "span_lte", "charge_ah", "discharge_ah",
                           "charge_wh", "discharge_wh",
                           "previous_stage_status", "operator_sg"],
            "local_logic": "pure; invoked by original D18 sequence owner",
            "installed_physical_driver": False,
            "bw600_physical": "A1_A7_REQUIRED",
        },
        "selection": "existing START owner; battery/model limits rechecked",
        "publication_transport": "operator-executed CLI stdin or file; no new API",
        "publication_expected_previous": True,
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
        "planned_exposure": planned_exposure(recipe),
        "remaining_gates": ["battery/profile envelope", "operator START",
                            "fresh source and edge lease", "original ExecutionPort"],
        "physical_start_authorized": False,
    }


def _expected_previous(library, name: str, version: int, expected: int | None):
    """Guard agent publication against concurrent edits; identical retry is OK."""
    if expected is None:
        return
    if type(expected) is not int or expected < 0 or version != expected + 1:
        raise ValueError("publication expected-previous revision mismatch")
    versions = library.versions(name)
    latest = versions[-1] if versions else 0
    if latest not in (expected, version):
        raise ValueError("publication revision changed; fetch latest")


def execute(args):
    action = args.action
    if action == "capabilities":
        return _capabilities()
    root = args.library_root.resolve(strict=True)
    lib, native = _libraries(root)
    composite = ResearchProgramLibrary(lib,native)
    if action in ("history", "status", "result"):
        if args.kind == "step":
            report = inspect_recipe_run(lib, args.session_id)
        else:
            from runtime.charge.programs.research_session_readback import (
                inspect_existing_research_session,
            )
            expected_program=None
            if args.kind == "composite":
                if args.program_id is None or args.program_version is None:
                    raise ValueError("composite result needs exact published program identity")
                expected_program=composite.load(
                    args.program_id,args.program_version)
            if args.session_file is None or not args.session_file.is_absolute():
                raise ValueError("native/composite requires explicit absolute canonical --session-file")
            report=inspect_existing_research_session(
                path=args.session_file,kind=args.kind,
                session_id=args.session_id,program=expected_program)
        if action != "history":
            report.pop("events", None)
        return report
    if action in ("validate", "publish"):
        document = _json_document(args)
        if args.kind == "composite":
            reviewed=validate_research_program(document)
            # Even validate must resolve each referenced existing executable
            # revision; no fabricated native/step capability.
            from runtime.charge.programs.research_program_schema import pin_program_dependencies
            pinned=pin_program_dependencies(reviewed,lib,native)
            status="VALIDATED"
            if action=="publish":
                _expected_previous(composite,reviewed["id"],reviewed["version"],
                                   args.expected_previous)
                try:
                    pinned=composite.save(document)
                    status="PUBLISHED"
                except (ValueError,FileExistsError):
                    if composite.load(reviewed["id"],reviewed["version"])!=pinned:
                        raise ValueError("published composite version differs")
                    status="ALREADY_PUBLISHED"
                if composite.load(reviewed["id"],reviewed["version"])!=pinned:
                    raise ValueError("composite readback mismatch")
            return {"status":status,"kind":"composite","id":reviewed["id"],
                    "version":reviewed["version"],"stage_count":len(reviewed["stages"]),
                    "bindings":pinned["bindings"],
                    "physical_start_authorized":False,
                    "live_composition_executor_installed":False}
        is_native = args.kind == "native"
        if is_native:
            reviewed = inspect_native_document(document)
            identity = (reviewed.name, reviewed.version)
            target = native
            if action == "publish":
                _expected_previous(target, identity[0], identity[1],
                                   args.expected_previous)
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
            _expected_previous(lib, recipe.recipe_id, recipe.version,
                               args.expected_previous)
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
                "planned_exposure": planned_exposure(recipe),
                "physical_start_authorized": False}
    if action == "readback":
        if args.kind=="composite":
            doc=composite.load(args.recipe_id,args.version)
            return {"status":"READBACK","kind":"composite",
                    "document":doc,"physical_start_authorized":False,
                    "live_composition_executor_installed":False}
        target = native if args.kind == "native" else lib
        doc = load_document(target, args.kind, args.recipe_id, args.version)
        summary = {"status": "READBACK", "kind": args.kind, "document": doc,
                   "physical_start_authorized": False}
        if args.kind == "step":
            summary["digest"] = lib.load(args.recipe_id, args.version).digest
            summary["archived"] = (lib.root / args.recipe_id / ".archived").exists()
        return summary
    if action == "prepare":
        if args.kind == "composite":
            doc=composite.load(args.recipe_id,args.version)
            return {"status":"PREPARED_SOURCE_ONLY","kind":"composite",
                    "id":doc["id"],"version":doc["version"],
                    "battery_id":doc["battery_id"],
                    "stage_order":[s["id"] for s in doc["stages"]],
                    "stage_owners":[{"id":s["id"],"operation":s["operation"]}
                                    for s in doc["stages"]],
                    "bindings":doc["bindings"],
                    "limits":doc["limits"],
                    "physical_start_authorized":False,
                    "local_hardware_composition_ready":False,
                    "next_required":"bind reviewed stages through original D18 cursor and ExecutionPort"}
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
            cmd.add_argument("--kind", choices=("step", "native", "composite"), default="step")
            origin = cmd.add_mutually_exclusive_group(required=True)
            origin.add_argument("--file", type=Path)
            origin.add_argument("--stdin", action="store_true",
                                help="bounded canonical JSON through operator stdin")
            if action == "publish":
                cmd.add_argument("--expected-previous", type=int,
                                 help="optimistic revision of existing library")
        if action == "readback":
            cmd.add_argument("--kind", choices=("step", "native", "composite"), default="step")
        if action in ("readback", "prepare", "simulate"):
            if action=="prepare":
                cmd.add_argument("--kind",choices=("step","composite"),default="step")
            cmd.add_argument("--id", dest="recipe_id", required=True)
            cmd.add_argument("--version", type=int, required=True)
        if action == "simulate":
            cmd.add_argument("--horizon-s", type=int, default=120)
            cmd.add_argument("--tick-s", type=int, default=2)
        if action in ("status", "history", "result"):
            cmd.add_argument("--session-id", required=True)
            cmd.add_argument("--kind", choices=("step","native","composite"),
                             default="step")
            cmd.add_argument("--session-file", type=Path,
                             help="existing canonical charge_session.json")
            cmd.add_argument("--program-id", type=str,
                             help="exact immutable program for composite results")
            cmd.add_argument("--program-version", type=int)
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
