"""P11 operator review command: pre-charge, append-only, OFF-only intent.

This route never runs the diagnostic or touches an execution port. It only
records explicit independent provenance against the existing typed review.
"""
from __future__ import annotations

from aiogram.filters import Command
import time
from typing import Any

from application.p11_operator_review import approve_p11_diagnostic_off


def install_p11_review_route(app: Any) -> None:
    if getattr(app,"_p11_review_route_installed",False):
        return

    @app.router.message(Command("p11_review"))
    async def p11_review_handler(message: Any) -> None:
        if not await app._check_chat_and_respond(message):
            return
        raw=(message.text or "").partition(" ")[2].strip()
        if not raw or "|" not in raw:
            await message.answer(
                "P11 review: /p11_review BATTERY_ID | independent-evidence-reference\n"
                "Only an existing complete reviewed Native RECOVERY budget can be amended. "
                "The session must be inactive. This records a candidate OFF reason; "
                "it does not START, pause or operate the charger.")
            return
        battery_id, separator, reference = raw.partition("|")
        controller=getattr(app,"charge_controller",None)
        try:
            result=await approve_p11_diagnostic_off(
                battery_id=battery_id.strip(),
                independent_reference=reference.strip(),
                reviewed_at=time.time(),
                session_active=(getattr(controller,"is_active",None) is not False),
            )
        except (ValueError, KeyError) as exc:
            await message.answer(f"P11 review denied: {exc}")
            return
        except Exception:
            await message.answer("P11 review denied: registry unavailable; no changes")
            return
        await message.answer(
            f"P11 reviewed reference recorded: {result.battery_id} / review #{result.review_id}. "
            "No START/ON/OFF performed. Native budget and physical admission "
            "must still pass independently.")

    @app.router.message(Command("p11_plan"))
    async def p11_plan_handler(message: Any) -> None:
        if not await app._check_chat_and_respond(message):
            return
        raw=(message.text or "").partition(" ")[2].strip()
        if not raw or "|" not in raw or len(raw)>12000:
            await message.answer(
                "P11 reviewed budget: /p11_plan BATTERY_ID | {reviewed_budget_json}\n"
                "Requires a current reviewed Native RECOVERY method/domain and "
                "the immutable saved recipe version. Records only a new review; "
                "the physical START guard remains closed.")
            return
        battery_id, _, source=raw.partition("|")
        try:
            import json
            from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
            from application.native_budget_review import record_native_budget_review
            library=NativeRecipeDraftLibrary(
                app._user_recipe_catalog.library.root.parent / "native_recipe_drafts")
            result=await record_native_budget_review(
                battery_id=battery_id.strip(),budget_document=json.loads(source),
                native_library=library,reviewed_at=time.time(),
                session_active=(getattr(getattr(app,"charge_controller",None),
                                        "is_active",None) is not False))
        except (ValueError,TypeError,KeyError,OSError) as exc:
            await message.answer(f"P11 plan denied: {exc}")
            return
        except Exception:
            await message.answer("P11 plan denied: review service unavailable")
            return
        blockers = getattr(result, "admission_blockers", ())
        details = ("\nAdmission HOLD: " + ", ".join(blockers)) if blockers else (
            "\nAdmission HOLD: no production Native bound producer")
        await message.answer(
            f"Native plan reviewed: {result.battery_id} / review #{result.review_id}. "
            "No START/ON/OFF performed. Native execution-phase coverage and "
            "physical exposure bounds are not yet established."
            + details)

    app._p11_review_route_installed=True


__all__=["install_p11_review_route"]
