"""Production Telegram START route through preflight and the V2 boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping
from uuid import uuid4

from .intents import OperatorIntent, OperatorIntentKind
from .production_start_execution_port import (
    ProductionStartExecutionPort,
    ProductionStartMode,
    ProductionStartPortResult,
)
from .start_plan import ApprovedStartPlan, approved_plan_from_preflight
from .start_preflight import StartPreflightService
from .start_request import StartIntentValidator, StartRequest


@dataclass(frozen=True)
class ProductionStartRouteResult:
    accepted: bool
    trace_id: str
    reason: str
    port_result: ProductionStartPortResult | None = None
    plan: ApprovedStartPlan | None = None


class ProductionStartRouteAdapter:
    """Convert one Telegram START intent into preflighted production execution."""

    def __init__(
        self,
        app: Any,
        *,
        mode: ProductionStartMode = ProductionStartMode.ACTIVE,
        port: ProductionStartExecutionPort | None = None,
    ) -> None:
        self.app = app
        self.mode = mode
        self.preflight = StartPreflightService(app)
        self.port = port or ProductionStartExecutionPort()

    async def submit(self, intent: OperatorIntent) -> ProductionStartRouteResult:
        trace_id = uuid4().hex
        if intent.kind is not OperatorIntentKind.START_CHARGE:
            return ProductionStartRouteResult(False, trace_id, "invalid_start_intent")

        if not StartIntentValidator.validate(intent.parameters):
            return ProductionStartRouteResult(False, trace_id, "invalid_start_intent")

        # Native recipe identity must be an atomic name/version pair.
        # Reject partial or malformed selections before preflight or actuation.
        name = intent.parameters.get("native_recipe_name")
        version = intent.parameters.get("native_recipe_version")
        if (name is None) != (version is None):
            return ProductionStartRouteResult(False, trace_id, "invalid_native_recipe_identity")
        if name is not None and (not isinstance(name, str) or not name.strip()
                                 or type(version) is not int or version < 1):
            return ProductionStartRouteResult(False, trace_id, "invalid_native_recipe_identity")
        research_id = intent.parameters.get("research_program_id")
        research_version = intent.parameters.get("research_program_version")
        if (research_id is None)!=(research_version is None):
            return ProductionStartRouteResult(False, trace_id, "invalid_research_program_identity")
        if research_id is not None and (
                type(research_id) is not str or not research_id
                or type(research_version) is not int or research_version<1
                or any(intent.parameters.get(key) is not None for key in (
                    "user_recipe_id","native_recipe_name"))):
            return ProductionStartRouteResult(False, trace_id, "invalid_research_program_identity")

        try:
            request = self._request_from_intent(intent)
            preflight = await self.preflight.evaluate(request)
        except (TypeError, ValueError, KeyError) as exc:
            return ProductionStartRouteResult(False, trace_id, f"invalid_start_request:{exc}")

        if not preflight.allowed:
            return ProductionStartRouteResult(
                False,
                trace_id,
                "preflight_denied:" + ",".join(preflight.reasons),
            )

        try:
            plan = approved_plan_from_preflight(preflight)
            execution_metadata = {
                "source": intent.source,
                "operator": intent.user,
                "intent": request.intent,
                "condition": request.condition,
                "intent_metadata": {
                    "user_recipe_id": intent.parameters.get("user_recipe_id"),
                    "user_recipe_version": intent.parameters.get("user_recipe_version"),
                    "native_recipe_name": intent.parameters.get("native_recipe_name"),
                    "native_recipe_version": intent.parameters.get("native_recipe_version"),
                    "research_program_id": intent.parameters.get("research_program_id"),
                    "research_program_version": intent.parameters.get("research_program_version"),
                },
            }
            if self.mode is ProductionStartMode.ACTIVE:
                port_result = await self.port.submit_active(
                    plan,
                    trace_id=trace_id,
                    execution_metadata=execution_metadata,
                )
            else:
                port_result = self.port.submit(
                    plan,
                    trace_id=trace_id,
                    mode=self.mode,
                    execution_metadata=execution_metadata,
                )
        except (TypeError, ValueError) as exc:
            return ProductionStartRouteResult(False, trace_id, f"route_rejected:{exc}")

        return ProductionStartRouteResult(
            port_result.accepted,
            trace_id,
            port_result.reason,
            port_result,
            plan,
        )

    @staticmethod
    def _request_from_intent(intent: OperatorIntent) -> StartRequest:
        values: Mapping[str, Any] = intent.parameters
        return StartRequest(
            profile=str(values["profile"]),
            capacity_ah=float(values["capacity_ah"]),
            battery_identity=values.get("battery_identity"),
            battery_id=str(values.get("battery_id", "operator-battery")),
            intent=values["intent"],
            condition=values["condition"],
            operator=intent.user,
            context={"source": intent.source, **{key: values.get(key) for key in (
                "user_recipe_id", "user_recipe_version", "native_recipe_name", "native_recipe_version",
                "research_program_id", "research_program_version",
            )}},
        )
