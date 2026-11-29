"""Observe an already completed physical AUTO STOP for the existing recipe.

This adapter never requests OFF, never delays OFF and never grants resume.
Only the existing exact AUTO session and durable step runner may be recorded.
"""
from __future__ import annotations

import logging
from typing import Any

from application.recipe_existing_session import ExistingRecipeBinding
from application.recipe_session_lifecycle import request_durable_recipe_stop

logger = logging.getLogger(__name__)


def capture_auto_recipe_stop_binding(app: Any, *, expected_token: str) -> ExistingRecipeBinding | None:
    controller = getattr(app, "charge_controller", None)
    binding = getattr(controller, "_existing_recipe_execution_binding", None)
    if not isinstance(binding, ExistingRecipeBinding):
        return None
    step = getattr(controller, "_step_recipe_session_identity", None)
    session_id = binding.session.identity.session_id
    if (not isinstance(expected_token, str)
            or expected_token != f"auto:{session_id}"
            or step is None
            or getattr(step, "session_id", None) != session_id):
        return None
    if binding.journal_path is None:
        logger.error("Existing recipe has no STOP-aware journal; cannot record STOP")
        return None
    return binding


async def record_after_owner_auto_stop(binding: ExistingRecipeBinding | None, *,
                                      reason: str) -> None:
    """Best-effort after the existing hard-stop/OFF was physically verified.

    A database, journal or analytics failure cannot undo the completed OFF or
    make the operator STOP fail. Pending exposures remain unresolved until
    independently settled by the existing reviewed-budget owner.
    """
    if binding is None:
        return
    try:
        await request_durable_recipe_stop(
            binding.session, reason=reason, state_path=binding.state_path,
            journal_path=binding.journal_path, reviewed_budget=binding.reviewed_budget)
    except Exception:
        logger.exception("Physical OFF completed, but recipe STOP journal reconciliation failed")
