"""Explicit read-only source contract for operator read models."""

from __future__ import annotations

import inspect
from dataclasses import replace
from typing import Any, Mapping

from operator_hmi import (
    HmiAuthority,
    HmiProcessState,
    OperatorHmiState,
    build_operator_hmi_state,
)
from rd6018_telemetry import telemetry_freshness
from runtime.diagnostics import DiagnosticAuthority
from runtime.journal import format_entry


class OperatorReadSource:
    """Expose production runtime reads through one explicit, non-writing boundary."""

    def __init__(self, app: Any, *, journal: Any = None) -> None:
        self._app = app
        self._journal = journal

    async def read_live(self) -> Mapping[str, Any]:
        return await self._app.hass.get_all_live()

    async def read_entities_status(self) -> tuple[Mapping[str, Any], ...]:
        rows = await self._app.hass.get_entities_status()
        return tuple(dict(row) for row in rows)

    def quarantine_reason(self) -> str | None:
        """Read the current safety interlock, never construct or rearm it."""
        guard = self.get("session_recovery_guard")
        if guard is None:
            guard = getattr(self.get("execution_port"), "session_recovery_guard", None)
        if not getattr(guard, "quarantined", False):
            return None
        state = getattr(guard, "state", None)
        return str(getattr(state, "reason", "") or "unknown")

    def hmi_state(self, live: Mapping[str, Any]) -> Any:
        state = build_operator_hmi_state(self._app, live)
        reason = self.quarantine_reason()
        if reason is None:
            return state
        # An active *saved* controller session is not active charging while
        # the durable D084 guard blocks all automatic controller ticks.
        # Retain the observed Output truth; never infer an OFF from the guard.
        output_off_proven = (
            not state.output_on and
            self.freshness(live, ("switch", "current")) and
            str(live.get("current", "")).strip() not in ("", "unknown", "unavailable")
            and self._current_near_zero(live.get("current"))
        )
        return replace(
            state,
            process_state=HmiProcessState.CONTAINMENT,
            authority=HmiAuthority.CONTAINMENT,
            title=("RD6018 · ЗАРЯД ОСТАНОВЛЕН · D084"
                   if output_off_proven else "RD6018 · КАРАНТИН D084 · проверьте Output"),
            regulator="—",
            progress="Автовозобновление зарядки заблокировано. Требуется разбор причины.",
            safety=("D084: MAIN Guard — подтверждение Iset/OCP не получено"
                    if "main_guard_current_ocp_transaction_unconfirmed" in reason
                    else "D084: защитный карантин контроллера"),
            attention="alarm",
            stage_status="⚠️ Карантин D084 — Imin не означает завершение заряда",
        )

    @staticmethod
    def _current_near_zero(value: Any) -> bool:
        try:
            return not isinstance(value, bool) and abs(float(value)) <= 0.05
        except (TypeError, ValueError):
            return False

    def get(self, name: str, default: Any = None) -> Any:
        return getattr(self._app, name, default)

    def controller(self) -> Any:
        return self.get("charge_controller")

    def manual_request(self) -> Any:
        manager = self.get("manual_session_manager")
        return getattr(manager, "request", None)

    def observer(self) -> Any:
        return self.get("rd_live_mix_observer")

    def pause_active(self) -> bool:
        checker = self.get("_operator_pause_active")
        return bool(checker()) if callable(checker) else False

    def journal(self) -> Any:
        return self._journal or self.get("journal_recorder") or self.get("journal")

    @staticmethod
    def freshness(live: Mapping[str, Any], fields: tuple[str, ...]) -> bool:
        return telemetry_freshness(live, fields).valid

    @staticmethod
    def format_journal_entry(entry: Any) -> str:
        return format_entry(entry) if hasattr(entry, "short_message") else str(entry)

    @staticmethod
    def hmi_from_snapshot(snapshot: Any) -> OperatorHmiState:
        process = {
            "IDLE": HmiProcessState.IDLE,
            "CHARGING": HmiProcessState.RUNNING,
            "FAULT": HmiProcessState.CONTAINMENT,
            "HANDS_OFF": HmiProcessState.HANDS_OFF,
        }.get(snapshot.state, HmiProcessState.CONTAINMENT)
        view = snapshot.snapshot
        authority_value = str(view.charge.program or "").lower()
        authority = HmiAuthority.MANUAL if authority_value == HmiAuthority.MANUAL.value else (
            HmiAuthority.AUTO if snapshot.state == "CHARGING" else (
                HmiAuthority.NONE if snapshot.state == "IDLE" else (
                    HmiAuthority.EXTERNAL if snapshot.state == "HANDS_OFF" else HmiAuthority.CONTAINMENT
                )
            )
        )
        return OperatorHmiState(
            process_state=process,
            authority=authority,
            title=f"RD6018 · {view.charge.stage}",
            output_on=bool(view.output.get("enabled")),
            regulator=view.charge.phase or "—",
            battery_label=str(view.battery.get("label", "") or ""),
            battery_voltage_v=view.telemetry.voltage,
            current_a=view.telemetry.current,
            power_w=view.output.get("power_w"),
            battery_temp_c=view.telemetry.temperature,
            psu_temp_c=view.telemetry.psu_temperature,
            target_voltage_v=view.charge.targets.get("voltage"),
            current_limit_a=view.charge.targets.get("current"),
            progress="" if authority_value == HmiAuthority.MANUAL.value else (view.charge.waiting_for or ""),
            safety=view.safety.reason or ("Защита: норма" if view.safety.allowed else "⚠️ Safety blocked"),
            attention="normal" if view.safety.allowed else "alarm",
            stage_status=str(view.charge.evidence.get("stage_status", "") or ""),
            stage_time=view.charge.timer_text,
            delivered_ah=view.telemetry.accumulated_ah,
        )


__all__ = ["OperatorReadSource", "DiagnosticAuthority", "HmiProcessState"]
