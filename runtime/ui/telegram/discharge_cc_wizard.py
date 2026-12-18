"""Ephemeral custom-CC Telegram form on the existing single text ingress.

Only produces an inert draft. Never registers another catch-all, another bot,
a hardware writer, a START confirmation or a persistent independent store.
"""
from __future__ import annotations

from dataclasses import dataclass
from html import escape
from time import monotonic
from typing import Any

from runtime.discharge.cc_custom_input import parse_custom_cc, resolve_custom_draft
from runtime.discharge.cc_profiles import BatteryCCSource, Scope
from runtime.ui.telegram.battery_selection import selected_battery_for_user
from runtime.ui.telegram.discharge_cc_custom import format_draft_message


FORM_TTL_S = 600


@dataclass(frozen=True)
class PendingCCForm:
    user_id: int
    battery_id: str
    scope: Scope
    created_monotonic: float


class CustomCCWizard:
    def __init__(self) -> None:
        self._pending: dict[int, PendingCCForm] = {}

    def begin(self, user_id: int, battery_id: str, scope: Scope, *,
              now: float | None = None) -> str:
        if not battery_id or not isinstance(scope, Scope):
            raise ValueError("selected_battery_and_scope_required")
        self._pending[user_id] = PendingCCForm(
            user_id, battery_id, scope,
            monotonic() if now is None else now,
        )
        return (
            f"⚙️ Произвольный CC ({'одна банка' if scope is Scope.CELL else 'АКБ'}).\n"
            f"Для АКБ {escape(battery_id)} введите ПЯТЬ значений через пробел:\n"
            "ток А, напряжение окончания В, макс. время мин, лимит А·ч, лимит Вт·ч.\n"
            "Пример: 3,6 1,75 120 10 20\n"
            "Напишите «отмена» для выхода.\n"
            "Форма создаёт только план, без включения нагрузки."
        )

    def cancel(self, user_id: int) -> bool:
        return self._pending.pop(user_id, None) is not None

    async def consume(self, message: Any, *, now: float | None = None) -> bool:
        user_id = getattr(getattr(message, "from_user", None), "id", None)
        form = self._pending.get(user_id)
        if form is None:
            return False
        elapsed = (monotonic() if now is None else now) - form.created_monotonic
        if elapsed < 0 or elapsed > FORM_TTL_S:
            self.cancel(user_id)
            await message.answer("Форма разряда устарела. Выберите режим заново.")
            return True
        text = (getattr(message, "text", "") or "").strip()
        if text.lower() in {"отмена", "cancel"}:
            self.cancel(user_id)
            await message.answer("Ввод параметров разряда отменён.")
            return True
        record = selected_battery_for_user(user_id)
        if record is None or record.identity.battery_id != form.battery_id:
            self.cancel(user_id)
            await message.answer("Выбранная АКБ изменилась. Выберите режим заново.")
            return True
        try:
            request = parse_custom_cc(
                "/bwcc_set " + form.scope.value + " " + text
            )
            # Existing registry currently lacks rated pack V/element count;
            # mark this calculation preview as provisional and never admit ON.
            source = BatteryCCSource(
                battery_id=record.identity.battery_id,
                c20_ah=float(record.identity.nominal_capacity_ah),
                series_cells=6, nominal_pack_v=12.,
                profile_reference="provisional:12V-SLI-6cells",
            )
            draft = resolve_custom_draft(source, request)
        except (ValueError, TypeError, AttributeError):
            await message.answer(
                "Неверные параметры. Введите пять положительных чисел "
                "«I Ucut минуты Ah Wh» или «отмена»."
            )
            return True
        self.cancel(user_id)
        await message.answer(format_draft_message(draft), parse_mode="HTML")
        return True
