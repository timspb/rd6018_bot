"""Optional Telegram command: attach independently measured pre/post evidence.

Reuses the established auth, router and battery registry. No FSM, file
upload, polling worker, second DB, scheduler, charge operation or automatic
function/recovery decision. All values/references are operator supplied.
"""
from __future__ import annotations

from typing import Any
import time

from aiogram.filters import Command

from application.functional_pair_input import parse_functional_pair_input
from application.service_functional_pair_record import append_operator_functional_pair

_PAIR_HELP = (
    "Парное испытание после ЗАВЕРШЁННОГО воздействия (не команда заряда):\n"
    "/battery_pair ID | metric | method_ref | preparation_ref | "
    "before_value,error,ISO8601,tempC,proof_ref,yes/no | "
    "after_value,error,ISO8601,tempC,proof_ref,yes/no | "
    "treatment_end_ISO8601,treatment_ref | min_useful_gain | "
    "min_service_value_or_- | max_temperature_delta_C | reviewer_ref\n"
    "metric: available_capacity_ah, matched_start_load_voltage_v, reserve_duration_s.\n"
    "Время строго с часовым поясом (например 2026-11-20T12:00:00Z). "
    "yes — оператор подтверждает соответствие методике; бот не проверяет "
    "приборную достоверность. min_useful_gain, min_service_value и "
    "max_temperature_delta_C должны происходить из конкретного протокола, "
    "а не из встроенных универсальных порогов. Два разных proof_ref обязательны.\n"
    "Пример только формата, НЕ фактические данные и НЕ готовая методика:\n"
    "/battery_pair DEMO | available_capacity_ah | C20:METHOD | prep:METHOD | "
    "40,1,2026-11-20T12:00:00Z,25,lab:before,yes | "
    "49,1,2026-11-25T12:00:00Z,25,lab:after,yes | "
    "2026-11-22T12:00:00Z,service:ended | 3 | 45 | 2 | review:operator\n"
    "Итог сохраняется только как свидетельство, не запускает START/OFF/MIX. "
    "Предыдущую запись можно увидеть через /battery_assess ID."
)


def install_functional_pair_route(app: Any) -> None:
    if getattr(app, "_functional_pair_route_installed", False):
        return

    @app.router.message(Command("battery_pair"))
    async def _record_functional_pair(message: Any) -> None:
        if not await app._check_chat_and_respond(message):
            return
        payload = (message.text or "").partition(" ")[2].strip()
        if not payload:
            await message.answer(_PAIR_HELP, parse_mode=None)
            return
        controller = getattr(app, "charge_controller", None)
        if controller is None or bool(getattr(controller, "is_active", True)):
            await message.answer(
                "Состояние владельца заряда недоступно или сессия активна: "
                "ввод результата завершённого воздействия отклонён; "
                "заряд не изменён.",
                parse_mode=None)
            return
        try:
            now_s = time.time()
            pair = parse_functional_pair_input(payload, now_s=now_s)
            result = await append_operator_functional_pair(
                pair=pair, reviewed_at=now_s)
        except (ValueError, KeyError) as exc:
            await message.answer(
                f"Парное испытание не записано: {exc}\n"
                "Параметры и требования: /battery_pair без аргументов.",
                parse_mode=None)
            return
        except Exception:
            # Never expose DB paths or tracebacks in the operator chat.
            await message.answer(
                "Парное испытание не записано: ошибка реестра. "
                "Ни один параметр заряда не изменён.", parse_mode=None)
            return
        verb = "уже зарегистрировано" if result.repeated else "зарегистрировано"
        await message.answer(
            f"Парное испытание АКБ {result.battery_id} {verb}: "
            f"review #{result.review_id}. Измеренный эффект {result.effect}; "
            f"показатель пригодности {result.function}. "
            "Не доказано химическое устранение PbSO4. "
            "Старые решения об опасности/необходимости заряда сохранены. "
            f"Просмотр: /battery_assess {result.battery_id}. "
            "Заряд и исполнительные команды не затронуты.",
            parse_mode=None,
        )

    app._functional_pair_route_installed = True
