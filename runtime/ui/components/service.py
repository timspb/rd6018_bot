"""Framework-neutral formatter for operator service details."""

from __future__ import annotations

import html
from typing import Optional

from application.operator_views import ServiceDetailsView


def _value(value: Optional[float], digits: int, suffix: str) -> str:
    return "—" if value is None else f"{value:.{digits}f} {suffix}"


def render_service_details_body(view: ServiceDetailsView) -> str:
    return "\n".join(
        [
            f"Управление: <code>{html.escape(view.authority)}</code>",
            f"Выход: <code>{'ON' if view.output_on else 'OFF'}</code>",
            f"Режим: <code>{html.escape(view.regulator or '—')}</code>",
            f"Этап: <code>{html.escape(view.stage)}</code>",
            f"Анализ: <code>{html.escape(view.v2_analysis)}</code>",
            f"Решение: <code>{html.escape(view.decision)}</code>",
            f"Защита/режим: <code>{html.escape(view.protection)} / {html.escape(view.regulation)}</code>",
            f"Связь: <code>{html.escape(view.heartbeat)}</code>",
            "Таймер безопасности и Modbus — в диагностике.",
        ]
    )


__all__ = ["render_service_details_body"]
