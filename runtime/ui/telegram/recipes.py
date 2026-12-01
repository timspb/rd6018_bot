"""Opt-in Telegram recipe catalog commands; no actuator or charge START route."""
from __future__ import annotations

import html
import json
from typing import Any

from aiogram.filters import Command

from runtime.charge.programs.recipe_catalog import RecipeCatalog
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.native_recipe_draft import validate_native_draft
from runtime.charge.programs.native_recipe_session import require_supported_native_execution
from runtime.charge.programs.native_recipe_parameters import native_recipe_parameters
from runtime.charge.programs.native_recipe_catalog import get_native_recipe
from runtime.charge.programs.recipe_editor import edit_step, insert_step, transform_steps
from runtime.charge.programs.recipe_preflight import inspect_recipe
from runtime.ui.telegram.recipe_buttons import catalog_markup, install_recipe_buttons


def format_catalog(catalog: RecipeCatalog) -> str:
    names = catalog.list_recipes()
    if not names:
        return ("No recipes yet. Use /recipe_quick voltage_V current_A minutes "
                "or /recipe_cycle voltage_V current_A charge_min rest_min repeats. "
                "Both save drafts without activating output.")
    rows = ["<b>Мои рецепты</b>"]
    active = set(catalog.active_recipes())
    for name in names:
        versions = catalog.library.versions(name)
        state = "активен" if name in active else "архив"
        rows.append(f"• <code>{html.escape(name)}</code> — v{max(versions)} ({state})")
    rows.append("Эти рецепты пока не запускаются через Telegram.")
    rows.append("Create a timed SET/OFF recipe without JSON or IDs: "
                "/recipe_quick voltage_V current_A minutes")
    rows.append("Repeated charge / OFF / diagnostic REST: "
                "/recipe_cycle voltage_V current_A charge_min rest_min repeats")
    rows.append("Exact-model reviewed FINISH software procedure: "
                "/recipe_finish (select the battery first; hardware HOLD)")
    rows.append("Methodology: diagnosis first; no Qout from unknown SOC. "
                "Before each optional capacity test: independently reviewed "
                "complete model-specific charge + REST; then matched CC "
                "discharge. Recovery only by diagnostic decision, and "
                "final recharge if serviceable. Charge/REST drafts alone "
                "do not prove recovery.")
    return "\n".join(rows)


def install_recipe_catalog_commands(app: Any, *, catalog: RecipeCatalog,
                                    native_drafts: NativeRecipeDraftLibrary | None = None) -> None:
    """Register non-destructive recipe library commands under existing chat ACL."""
    if getattr(app, "_recipe_catalog_commands_installed", False):
        return

    async def _allowed(message: Any) -> bool:
        return bool(await app._check_chat_and_respond(message))

    if native_drafts is None:
        native_drafts = NativeRecipeDraftLibrary(catalog.library.root.parent / "native_recipe_drafts")
    install_recipe_buttons(app, catalog=catalog, native_drafts=native_drafts)

    @app.router.message(Command("native_copy"))
    async def _native_copy(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split()
        if len(parts) != 3:
            await message.answer("Формат: /native_copy native_efb_normal my_efb")
            return
        try:
            source, name = parts[1:]
            get_native_recipe(source)
            draft = native_drafts.save(name, 1, {
                "schema": 1, "base_recipe_id": source,
                "execution_kind": "native_authority", "overrides": {},
            })
        except (ValueError, KeyError, FileExistsError, OSError) as exc:
            await message.answer("Ошибка копирования: " + html.escape(str(exc)),
                                 parse_mode=app.ParseMode.HTML)
            return
        await message.answer(
            f"Сохранена копия <code>{html.escape(name)}</code> v1 "
            f"из <code>{html.escape(draft.base_recipe_id)}</code>. "
            "Оригинал не изменён; копия пока не активируется.",
            parse_mode=app.ParseMode.HTML,
        )

    @app.router.message(Command("native_set"))
    async def _native_set(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split()
        if len(parts) != 4:
            await message.answer("Формат: /native_set my_efb charge.main.efb_voltage_v 14.8")
            return
        try:
            name, key, raw = parts[1:]
            versions = native_drafts.versions(name)
            if not versions:
                raise FileNotFoundError("копия не найдена")
            current = native_drafts.load(name, versions[-1])
            specs = {spec.key: spec for spec in native_recipe_parameters(current.base_recipe_id)}
            spec = specs.get(key)
            if spec is None:
                raise ValueError("параметр недоступен для этого рецепта")
            value = int(raw) if spec.value_type is int else float(raw.replace(",", "."))
            # Preserve exact integer type and refuse fractional truncation.
            if spec.value_type is int and str(value) != raw:
                raise ValueError("необходимо целое число")
            overrides = dict(current.overrides)
            overrides[key] = value
            changed = validate_native_draft({
                **current.as_document(), "overrides": overrides,
            })
            require_supported_native_execution(changed)
            native_drafts.save(name, versions[-1] + 1, changed.as_document())
        except (ValueError, KeyError, FileExistsError, FileNotFoundError, OSError) as exc:
            await message.answer("Ошибка настройки: " + html.escape(str(exc)),
                                 parse_mode=app.ParseMode.HTML)
            return
        await message.answer(
            f"<code>{html.escape(name)}</code> v{versions[-1] + 1}: "
            f"<code>{html.escape(key)}</code> = {html.escape(str(value))}. "
            "Версия сохранена, активная зарядка не изменена.",
            parse_mode=app.ParseMode.HTML,
        )

    @app.router.message(Command("native_show"))
    async def _native_show(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split()
        if len(parts) != 2:
            await message.answer("Формат: /native_show my_efb")
            return
        try:
            name = parts[1]
            versions = native_drafts.versions(name)
            if not versions:
                raise FileNotFoundError("копия не найдена")
            draft = native_drafts.load(name, versions[-1])
        except (ValueError, FileNotFoundError, OSError) as exc:
            await message.answer("Ошибка просмотра: " + html.escape(str(exc)),
                                 parse_mode=app.ParseMode.HTML)
            return
        overrides = "\n".join(
            f"<code>{html.escape(k)}</code> = {html.escape(str(v))}"
            for k, v in draft.overrides
        ) or "Нет изменений относительно оригинала"
        await message.answer(
            f"<b>{html.escape(name)} v{versions[-1]}</b>\n"
            f"Оригинал: <code>{html.escape(draft.base_recipe_id)}</code>\n"
            f"{overrides}\nКопия пока не применяется к контроллеру.",
            parse_mode=app.ParseMode.HTML,
        )

    @app.router.message(Command("recipes"))
    async def _recipes(message: Any) -> None:
        if not await _allowed(message):
            return
        await message.answer(format_catalog(catalog), parse_mode=app.ParseMode.HTML,
                             reply_markup=catalog_markup(catalog))
    @app.router.message(Command("recipe_copy"))
    async def _copy(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split()
        if len(parts) != 4:
            await message.answer("Формат: /recipe_copy источник версия новое_имя")
            return
        try:
            result = catalog.duplicate(parts[1], int(parts[2]), parts[3])
        except (ValueError, FileNotFoundError, FileExistsError) as exc:
            await message.answer(f"Копирование отклонено: {html.escape(str(exc))}",
                                 parse_mode=app.ParseMode.HTML)
            return
        await message.answer(f"Сохранено: {html.escape(result.recipe_id)} v{result.version}")

    @app.router.message(Command("recipe_archive"))
    async def _archive(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split()
        if len(parts) != 2:
            await message.answer("Формат: /recipe_archive имя")
            return
        try:
            catalog.archive(parts[1])
        except (ValueError, FileNotFoundError, FileExistsError) as exc:
            await message.answer(f"Архивация отклонена: {html.escape(str(exc))}",
                                 parse_mode=app.ParseMode.HTML)
            return
        await message.answer(f"Рецепт {html.escape(parts[1])} архивирован; версии сохранены.")

    @app.router.message(Command("recipe_finish"))
    async def _finish_recipe(message: Any) -> None:
        """Select CURRENT reviewed exact-model FINISH without typed IDs or numbers.

        This saves a shared immutable *software-only* procedure. START is held
        before physical enable until an independent FINISH proof owner exists.
        No generic chemistry recipe and no hidden voltage defaults.
        """
        if not await _allowed(message):
            return
        from runtime.ui.telegram.battery_selection import selected_battery_for_user
        from pb_domain import ChargeIntent
        from battery_registry import latest_service_review
        from uuid import uuid4
        user_id=message.from_user.id if message.from_user else 0
        selected=selected_battery_for_user(user_id)
        if selected is None:
            await message.answer("Select a registered battery before FINISH.",
                                 parse_mode=None)
            return
        try:
            record=await latest_service_review(selected.identity.battery_id)
            if (record is None or record.current is not True
                    or record.identity != selected.identity
                    or record.intent is not ChargeIntent.NORMAL
                    or record.recipe_scope != "default"
                    or record.evidence.dangerous_defect is not False):
                raise ValueError("current_safe_exact_model_finish_review_required")
            review=record.evidence.manufacturer_finish_review
            from application.manufacturer_finish_existing_owner import make_reviewed_finish_recipe
            name="finish_"+uuid4().hex[:12]
            recipe=make_reviewed_finish_recipe(
                review,battery=record.identity,recipe_id=name,version=1,
                max_voltage_v=catalog.library.max_voltage_v,
                max_current_a=catalog.library.max_current_a)
            from runtime.charge.programs.recipe_studio_import import inspect_step_document
            doc={"id":recipe.recipe_id,"version":1,"steps":list(recipe.steps)}
            if not inspect_step_document(
                    doc,max_voltage_v=catalog.library.max_voltage_v,
                    max_current_a=catalog.library.max_current_a).start_eligible:
                raise ValueError("finish_recipe_schema_rejected")
            saved=catalog.library.save(doc)
        except (ValueError,TypeError,AttributeError,OSError) as exc:
            await message.answer("FINISH not prepared: "+str(exc)[:180],
                                 parse_mode=None)
            return
        await message.answer(
            f"Reviewed FINISH procedure for {record.identity.manufacturer} "
            f"{record.identity.model}: {saved.recipe_id} v1. "
            f"Uset={review.program.voltage_setpoint_v:g} V, "
            f"Iset={review.program.current_setpoint_a:g} A; "
            f"reviewed CV tail <= {review.program.endpoint_current_upper_a:g} A "
            f"with independent hold >= {review.program.endpoint_hold_s:g} s. "
            "Same immutable procedure in PC Studio and Telegram. "
            "PHYSICAL START: HOLD until FINISH containment and Native "
            "clock proof are accepted. This command neither energizes "
            "the output nor claims battery function restored.",parse_mode=None)

    @app.router.message(Command("recipe_quick"))
    async def _quick_recipe(message: Any) -> None:
        """Save an operator-specified, timed SET -> OFF recipe in shared catalog.

        No invented manufacturer method, physical START, extra schema or writer.
        """
        if not await _allowed(message):
            return
        pieces = str(message.text or "").split()
        if len(pieces) not in (4,5):
            await message.answer(
                "Формат: /recipe_quick напряжение_В ток_А минуты. Не требуются JSON и внутренний ID; необязательное имя можно поставить после команды.", parse_mode=None)
            return
        try:
            from math import isfinite
            # No internal ID required: an optional human-supplied ASCII name
            # is supported for convenience; otherwise we allocate the label.
            from uuid import uuid4
            name = pieces[1] if len(pieces)==5 else "quick_"+uuid4().hex[:10]
            numbers = pieces[-3:]
            voltage = float(numbers[0].replace(",", "."))
            current = float(numbers[1].replace(",", "."))
            minutes = float(numbers[2].replace(",", "."))
            if not (all(isfinite(v) and v > 0 for v in
                        (voltage, current, minutes)) and minutes <= 7 * 24 * 60):
                raise ValueError("finite positive U/I/minutes and <=7 days required")
            if catalog.library.versions(name):
                raise ValueError("recipe_name_already_exists")
            document = {
                "id": name, "version": 1,
                "steps": [
                    {"action": "set",
                     "params": {"voltage_v": voltage, "current_a": current},
                     "until": {"after_seconds": minutes * 60.0}},
                    {"action": "off", "params": {},
                     "until": {"after_seconds": 1.0}},
                ],
            }
            from runtime.charge.programs.recipe_studio_import import inspect_step_document
            admission = inspect_step_document(
                document, max_voltage_v=catalog.library.max_voltage_v,
                max_current_a=catalog.library.max_current_a)
            if not admission.start_eligible:
                raise ValueError("quick_recipe_not_start_eligible")
            result = catalog.library.save(document)
        except (FileExistsError, OSError):
            await message.answer(
                "Recipe not saved: name may already exist or storage is unavailable.",
                parse_mode=None)
            return
        except (ValueError, TypeError) as exc:
            await message.answer(
                "\u0420\u0435\u0446\u0435\u043f\u0442 \u043d\u0435 \u0441\u043e\u0445\u0440\u0430\u043d\u0451\u043d: " + str(exc)[:180], parse_mode=None)
            return
        await message.answer(
            f"\u0420\u0435\u0446\u0435\u043f\u0442 {result.recipe_id} v{result.version} \u0441\u043e\u0445\u0440\u0430\u043d\u0451\u043d. "
            f"SET {voltage:g} \u0412 / {current:g} \u0410 \u043d\u0430 {minutes:g} \u043c\u0438\u043d \u2192 OFF. "
            "\u0414\u043e\u0441\u0442\u0443\u043f\u0435\u043d \u0432 \u043e\u0431\u0449\u0435\u043c \u043a\u0430\u0442\u0430\u043b\u043e\u0433\u0435 Telegram \u0438 PC Recipe Studio. "
            "\u041a\u043e\u043c\u0430\u043d\u0434\u0430 \u043d\u0435 \u0432\u043a\u043b\u044e\u0447\u0430\u0435\u0442 \u0432\u044b\u0445\u043e\u0434 \u0438 \u043d\u0435 \u0437\u0430\u043c\u0435\u043d\u044f\u0435\u0442 \u043f\u0440\u043e\u0432\u0435\u0440\u043a\u0443 START.",
            parse_mode=None)

    @app.router.message(Command("recipe_cycle"))
    async def _cycle_recipe(message: Any) -> None:
        """Author an explicit timed charge/REST sequence through the shared library.

        Every repeat is SET -> verified OFF -> inactive WAIT. This is NOT a
        discharge cycle or an automatic battery-recovery strategy; the existing
        execution owner still has exclusive START and physical admission.
        """
        if not await _allowed(message):
            return
        pieces = str(message.text or "").split()
        if len(pieces) not in (6, 7):
            await message.answer(
                "Format: /recipe_cycle [name] voltage_V current_A charge_min "
                "rest_min repeats (1..20). Only a draft; no automatic START.",
                parse_mode=None)
            return
        try:
            from math import isfinite
            from uuid import uuid4
            values = pieces[-5:]
            name = pieces[1] if len(pieces) == 7 else "cycle_" + uuid4().hex[:10]
            voltage, current, on_min, rest_min = (
                float(v.replace(",", ".")) for v in values[:4]
            )
            if (not all(isfinite(x) and x > 0 for x in
                        (voltage, current, on_min, rest_min))
                    or not values[4].isascii() or not values[4].isdigit()
                    or not values[4].startswith(tuple("123456789"))):
                raise ValueError("positive finite U/I/on/rest and integer repeats required")
            repeats = int(values[4])
            if (repeats < 1 or repeats > 20
                    or repeats * (on_min + rest_min) > 7 * 24 * 60):
                raise ValueError("repeats or total schedule exceeds bounded limit")
            if catalog.library.versions(name):
                raise ValueError("recipe_name_already_exists")
            steps = []
            for _ in range(repeats):
                steps.extend((
                    {"action": "set", "params": {
                        "voltage_v": voltage, "current_a": current},
                     "until": {"after_seconds": on_min * 60.0}},
                    {"action": "off", "params": {},
                     "until": {"after_seconds": 1.0}},
                    {"action": "wait", "params": {},
                     "until": {"after_seconds": rest_min * 60.0}},
                ))
            document = {"id": name, "version": 1, "steps": steps}
            from runtime.charge.programs.recipe_studio_import import inspect_step_document
            reviewed = inspect_step_document(
                document, max_voltage_v=catalog.library.max_voltage_v,
                max_current_a=catalog.library.max_current_a,
            )
            if not reviewed.start_eligible:
                raise ValueError("cycle_not_start_eligible")
            saved = catalog.library.save(document)
        except (ValueError, TypeError) as exc:
            await message.answer("Cycle not saved: " + str(exc)[:180],
                                 parse_mode=None)
            return
        except (OSError, FileExistsError):
            await message.answer("Cycle not saved: immutable library write failed.",
                                 parse_mode=None)
            return
        await message.answer(
            f"Cycle {saved.recipe_id} v{saved.version} saved: "
            f"{repeats}x SET {voltage:g}V/{current:g}A for {on_min:g} min "
            f"-> OFF -> REST {rest_min:g} min. "
            "Same recipe in PC Studio and Telegram. It does NOT discharge "
            "a battery or authorize any hardware START.", parse_mode=None)

    @app.router.message(Command("recipe_new"))
    async def _new(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split(maxsplit=2)
        if len(parts) != 3:
            await message.answer("Формат: /recipe_new имя JSON_массива_шагов")
            return
        try:
            steps = json.loads(parts[2])
            result = catalog.library.save({"id": parts[1], "version": 1, "steps": steps})
        except (ValueError, TypeError, FileExistsError, OSError) as exc:
            await message.answer(f"Сохранение отклонено: {html.escape(str(exc))}",
                                 parse_mode=app.ParseMode.HTML)
            return
        await message.answer(f"Создан рецепт {html.escape(result.recipe_id)} v1")

    @app.router.message(Command("recipe_version"))
    async def _version(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split(maxsplit=2)
        if len(parts) != 3:
            await message.answer("Формат: /recipe_version имя JSON_массива_шагов")
            return
        try:
            result = catalog.next_version(parts[1], json.loads(parts[2]))
        except (ValueError, TypeError, FileNotFoundError, FileExistsError, OSError) as exc:
            await message.answer(f"Новая версия отклонена: {html.escape(str(exc))}",
                                 parse_mode=app.ParseMode.HTML)
            return
        await message.answer(f"Сохранена {html.escape(result.recipe_id)} v{result.version}")

    @app.router.message(Command("recipe_show"))
    async def _show(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split()
        if len(parts) != 3:
            await message.answer("Формат: /recipe_show имя версия")
            return
        try:
            recipe = catalog.library.load(parts[1], int(parts[2]))
        except (ValueError, FileNotFoundError, OSError) as exc:
            await message.answer(f"Просмотр отклонён: {html.escape(str(exc))}",
                                 parse_mode=app.ParseMode.HTML)
            return
        from runtime.ui.telegram.recipe_menu_view import step_summary
        versions=catalog.library.versions(recipe.recipe_id)
        archived=(catalog.library.root / recipe.recipe_id / ".archived").exists()
        text=step_summary(recipe,archived=archived,latest=versions[-1])
        if len(text)>3800:
            await message.answer("Recipe too long for one Telegram message.",
                                 parse_mode=None)
            return
        await message.answer(text, parse_mode=app.ParseMode.HTML)

    @app.router.message(Command("recipe_set"))
    async def _set_field(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split()
        if len(parts) != 6:
            await message.answer("Формат: /recipe_set имя версия шаг поле значение")
            return
        try:
            name, version, index, field, raw_value = parts[1:]
            if field not in {"voltage_v", "current_a", "after_seconds", "timeout_seconds",
                             "voltage_gte", "voltage_lte", "current_gte",
                             "current_lte", "temperature_gte", "temperature_lte"}:
                raise ValueError("unsupported field")
            field = field if field in {"voltage_v", "current_a", "timeout_seconds"} else "until:" + field
            value = float(raw_value.replace(",", "."))
            result = edit_step(catalog, name, int(version), int(index) - 1,
                               field=field, value=value)
        except (ValueError, IndexError, FileNotFoundError, OSError) as exc:
            await message.answer(f"Изменение отклонено: {html.escape(str(exc))}",
                                 parse_mode=app.ParseMode.HTML)
            return
        await message.answer(f"Сохранена {html.escape(result.recipe_id)} v{result.version}")

    @app.router.message(Command("recipe_insert"))
    async def _insert(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split(maxsplit=4)
        if len(parts) != 5:
            await message.answer("Формат: /recipe_insert имя версия позиция JSON_шага")
            return
        try:
            name, version, position, raw = parts[1:]
            step = json.loads(raw)
            updated = insert_step(catalog, name, int(version), int(position) - 1, step)
        except (ValueError, TypeError, IndexError, OSError) as exc:
            await message.answer(f"Вставка отклонена: {html.escape(str(exc))}",
                                 parse_mode=app.ParseMode.HTML)
            return
        await message.answer(f"Создана {html.escape(updated.recipe_id)} v{updated.version}")

    @app.router.message(Command("recipe_delete_step"))
    async def _delete_step(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split()
        if len(parts) != 4:
            await message.answer("Формат: /recipe_delete_step имя версия шаг")
            return
        try:
            result = transform_steps(catalog, parts[1], int(parts[2]), "delete", int(parts[3]) - 1)
        except (ValueError, OSError) as exc:
            await message.answer(f"Удаление отклонено: {html.escape(str(exc))}", parse_mode=app.ParseMode.HTML)
            return
        await message.answer(f"Сохранена {html.escape(result.recipe_id)} v{result.version}")

    @app.router.message(Command("recipe_move_step"))
    async def _move_step(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split()
        if len(parts) != 5:
            await message.answer("Формат: /recipe_move_step имя версия шаг новое_место")
            return
        try:
            result = transform_steps(catalog, parts[1], int(parts[2]), "move",
                                     int(parts[3]) - 1, destination=int(parts[4]) - 1)
        except (ValueError, OSError) as exc:
            await message.answer(f"Перестановка отклонена: {html.escape(str(exc))}", parse_mode=app.ParseMode.HTML)
            return
        await message.answer(f"Сохранена {html.escape(result.recipe_id)} v{result.version}")

    @app.router.message(Command("recipe_condition"))
    async def _condition(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split()
        if len(parts) != 6:
            await message.answer("Формат: /recipe_condition имя версия шаг условие значение")
            return
        try:
            result = transform_steps(catalog, parts[1], int(parts[2]), "condition",
                                     int(parts[3]) - 1, condition=parts[4],
                                     threshold=float(parts[5].replace(",", ".")))
        except (ValueError, OSError) as exc:
            await message.answer(f"Условие отклонено: {html.escape(str(exc))}", parse_mode=app.ParseMode.HTML)
            return
        await message.answer(f"Сохранена {html.escape(result.recipe_id)} v{result.version}")

    @app.router.message(Command("recipe_check"))
    async def _check_recipe(message: Any) -> None:
        if not await _allowed(message):
            return
        parts = str(message.text or "").split()
        if len(parts) != 3:
            await message.answer("Формат: /recipe_check имя версия")
            return
        try:
            recipe = catalog.library.load(parts[1], int(parts[2]))
            report = inspect_recipe(recipe)
        except (ValueError, OSError) as exc:
            await message.answer(f"Проверка отклонена: {html.escape(str(exc))}",
                                 parse_mode=app.ParseMode.HTML)
            return
        verdict = "Структура PASS" if report.admissible_structure else "Структура FAIL"
        issues = [*report.problems, *report.warnings]
        details = "\n".join(html.escape(item) for item in issues)
        await message.answer(f"{verdict}: {html.escape(recipe.recipe_id)} v{recipe.version}\\n"
                             f"{details}\\nЭто не разрешение аппаратного START.",
                             parse_mode=app.ParseMode.HTML)

    app._recipe_catalog_commands_installed = True
