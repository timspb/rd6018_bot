"""Read-only technical service details (live and immutable DTO)."""
from __future__ import annotations
import html
from typing import Any, Mapping
from application.operator_views import ServiceDetailsView
from runtime.safety.protection_boundary import assess_protection
from .hmi_state import OperatorHmiState
from .hmi_values import _finite, _value

def render_operator_service_details(app: Any, state: OperatorHmiState, live: Mapping[str, Any]) -> str:
    """Technical read-only details kept outside the operator screen."""
    lines = ["<b>🛠 Сервисная информация</b>"]
    lines.append(f"Управление: <code>{html.escape(state.authority.value)}</code>")
    lines.append(f"Выход: <code>{'ON' if state.output_on else 'OFF'}</code>")
    lines.append(f"Режим: <code>{html.escape(state.regulator or '—')}</code>")
    controller = getattr(app, "charge_controller", None)
    if controller is not None:
        try:
            snapshot = controller.ui_support_snapshot()
        except Exception:
            snapshot = {}
        lines.append(f"Этап: <code>{html.escape(str(getattr(controller, 'current_stage', '—')))}</code>")
        lines.append(f"Анализ: <code>{'available' if snapshot.get('runtime_analysis_available') else 'unavailable'}</code>")
        lines.append(f"Решение: <code>{html.escape(str(snapshot.get('decision') or '—'))}</code>")
    protection = html.escape(assess_protection(live).verdict.value)
    regulation = html.escape(str(live.get("regulation_code") or "—"))
    lines.extend(
        [
            f"Защита/режим: <code>{protection} / {regulation}</code>",
            f"Связь: <code>{html.escape(str(live.get('last_reported') or live.get('last_updated') or '—'))}</code>",
            "Таймер безопасности и Modbus — в диагностике.",
        ]
    )
    return "\n".join(lines)


def render_operator_service_details_view(view: ServiceDetailsView) -> str:
    lines = ["<b>🛠 Сервисная информация</b>"]
    lines.extend([
        f"Управление: <code>{html.escape(view.authority)}</code>",
        f"Выход: <code>{'ON' if view.output_on else 'OFF'}</code>",
        f"Режим: <code>{html.escape(view.regulator or '—')}</code>",
        f"Этап: <code>{html.escape(view.stage)}</code>",
        f"Анализ: <code>{view.v2_analysis}</code>",
        f"Решение: <code>{html.escape(view.decision)}</code>",
        f"Защита/режим: <code>{html.escape(view.protection)} / {html.escape(view.regulation)}</code>",
        f"Связь: <code>{html.escape(view.heartbeat)}</code>",
        "Таймер безопасности и Modbus — в диагностике.",
    ])
    return "\n".join(lines)
