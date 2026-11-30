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
from application.functional_pair_named_input import (
    WORKSHEET_HELP, parse_named_functional_pair,
)
from application.service_functional_pair_record import append_operator_functional_pair
from runtime.ui.telegram.functional_pair_worksheet import render_registered_pair_worksheet

def install_functional_pair_route(app: Any) -> None:
    if getattr(app, "_functional_pair_route_installed", False):
        return

    @app.router.message(Command("battery_pair"))
    async def _record_functional_pair(message: Any) -> None:
        if not await app._check_chat_and_respond(message):
            return
        fragments=(message.text or "").split(maxsplit=1)
        payload=fragments[1].strip() if len(fragments)>1 else ""
        if not payload:
            from runtime.ui.telegram.battery_selection import selected_battery_for_user
            user = getattr(message, "from_user", None)
            selected = selected_battery_for_user(getattr(user, "id", 0) or 0)
            payload = selected.identity.battery_id if selected is not None else ""
            if not payload:
                await message.answer(WORKSHEET_HELP, parse_mode=None)
                return
        if ("\n" not in payload and "|" not in payload
                and not payload.startswith("\u0410\u041a\u0411:")):
            # ID-only is a read-only template request, NOT a new review.
            # Use the existing registry; never infer protocol thresholds.
            try:
                worksheet = render_registered_pair_worksheet(payload)
                from battery_registry import get_battery
                registered = await get_battery(payload.strip())
                if registered is None:
                    raise KeyError("functional_pair_registered_battery_required")
            except (ValueError, KeyError):
                await message.answer('АКБ не найдена в реестре. Выберите зарегистрированную АКБ или укажите её точный ID.', parse_mode=None)
                return
            except Exception:
                await message.answer('Реестр АКБ временно недоступен. Запись не выполнялась.', parse_mode=None)
                return
            await message.answer(worksheet, parse_mode=None)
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
            pair = (parse_named_functional_pair(payload,now_s=now_s)
                    if payload.startswith("\u0410\u041a\u0411:") else
                    parse_functional_pair_input(payload,now_s=now_s))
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
