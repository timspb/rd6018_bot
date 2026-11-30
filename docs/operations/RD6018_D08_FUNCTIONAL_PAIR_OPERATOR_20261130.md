# RD6018 D08/P4 — операторский ввод сопоставимых испытаний АКБ

**Статус:** source-only, 30.11.2026. Функция входит в отключаемый модуль `service_assessment` (внутри действующего `ModuleManager`). Не установлена на node104. Исходное состояние Git: `main`, `345035a2`, наследованный незакоммиченный D08 WIP сохранён.

## Назначение и границы

Команда `/battery_pair` записывает документированную **пару функциональных испытаний** АКБ *до* и *после уже оконченного* обслуживания. Используется прежний `battery_service_reviews` SQLite, без отдельной БД, очереди, нового диагностического цикла, таймеров или исполнительных команд. В UI результат появляется через `/battery_assess ID`. Команда не запускает заряд, не меняет U/I, не включает OFF/ON, MAIN/MIX/DESULF, не является допуском к START. При активной сессии бот отвергает ввод.

Существующая научная модель `runtime/charge/evidence/functional_comparison.py` сравнивает *независимые* функциональные измерения с интервалами неопределённости. Само сравнение не доказывает растворение PbSO4 и не доказывает причинность улучшения. Измерения, ссылки, методика, качество протокола и допустимая температурная разница указываются **оператором**. Бот не проверяет лабораторную достоверность и не назначает универсальную норму или численный допуск.

## Команда

```text
/battery_pair ID | metric | method_ref | preparation_ref | before | after | treatment_end | min_useful_gain | min_service_value_or_- | max_temperature_delta_C | reviewer_ref
```

Группы `before` и `after` имеют шесть значений через запятую (без пробелов внутри ссылок): `value,uncertainty,ISO8601_with_timezone,temp_C,evidence_ref,yes/no`. Группа `treatment_end`: `ISO8601_with_timezone,treatment_ref`. Все времена обязательны с явным смещением относительно UTC (например, `2026-11-25T12:00:00Z` или `+03:00`). `yes` означает *заявленное* подтверждение исполнения той же методики, не независимое подтверждение бота.

Доступные физические метрики: `available_capacity_ah`, `matched_start_load_voltage_v`, `reserve_duration_s`. `min_useful_gain` задаёт практически значимое улучшение в единицах *той же* метрики, `min_service_value_or_-` — независимо установленный порог пригодности либо `-` при отсутствии, `max_temperature_delta_C` — заранее рассмотренная граница сопоставимости испытаний.

**Только демонстрация формата (НЕ реальные измерения Leoch 72 А·ч, НЕ утверждённая методика):**

```text
/battery_pair DEMO | available_capacity_ah | C20:METHOD | prep:METHOD | 40,1,2026-11-20T12:00:00Z,25,lab:before,yes | 49,1,2026-11-25T12:00:00Z,25,lab:after,yes | 2026-11-22T12:00:00Z,service:ended | 3 | 45 | 2 | review:operator
```

`/battery_pair` без параметров показывает справку. До отправки требуется реальная регистрация АКБ, два разных протокольно независимых свидетельства, и строгое `before_time < treatment_end < after_time <= now`. Система отвергает неизвестную метрику, нечисловые/NaN/Infinity значения, неуказанный часовой пояс, отсутствующие ссылки, несопоставимые температуру/методику и неподтверждённый протокол. При `UNKNOWN` итогового эффекта по интервальной арифметике сопоставимая пара может быть сохранена, но не объявляется успешной.

## Управление согласованностью и безопасностью

- Вызовы реализованы отдельными модулями: `application/functional_pair_input.py` (строгий разбор), `application/service_functional_pair_record.py` (политика дополнения записи), `runtime/ui/telegram/functional_pair_route.py` (Telegram), прежний `battery_registry.py` (единственный persistent owner). Композиция лишь через `integrations/service_assessment/module.py`.
- Если текущая запись `NORMAL` и актуальна, новая пара **дополняет** её, сохраняя прежнее независимо зарегистрированное состояние опасного дефекта, наличие/отсутствие потребности в заряде и их ссылки. Не меняет `ServiceAssessment.strategy` на основании самого сравнения. Если старая запись неактуальна, её решения **не переносятся**: создаётся самостоятельная нейтральная запись; её исходная `function` остаётся `UNKNOWN`.
- Текущая специализированная запись `RECOVERY` или запись с `reviewed_budget/desulfation_domain` **не переназначается** на новый `review_id`. Требуется отдельная штатная работа с существующим владельцем recovery-review.
- Повтор точной пары на текущей записи возвращает прежний `review_id` без новой записи. Другой независимый review или смена содержимого реестра между чтением и записью отклоняются в **одном условном SQL INSERT…SELECT** по `expected_latest_review_id` и исходному полному снимку строки батареи. Никаких искусственных криптографических ключей или дополнительных блокировок.
- Операторская авторизация — прежний `app._check_chat_and_respond`. Команда доступна лишь при установленном и включённом модуле. Ошибки сохранения не вызывают компенсирующих команд к RD6018.
- Старые `battery_service_reviews` без пары читаются, как прежде. Существующая схема SQLite не менялась. При внесении нового review старый review сохранён как историческая запись.

## Проверка исходного кода

Windows HOME-PC `E:/CODEX/rd6018_bot/.venv/Scripts/python.exe`; 15 тестовых модулей (парная оценка, новый ввод и SQLite-сериализация, DESULF owner, старые preflight/registry, модульный менеджер, MAIN Guard, Native CV, dry-run стека, симуляторы, START route):

**205 tests PASS; 70 subtests PASS; `pytest.main` return=0; только `MainThread` после завершения; процесс завершился с exit=0.** Сохранена строгая проверка тестовых подключений SQLite: тесты `tests/test_start_preflight.py` освобождают их в `asyncTearDown`; ранее аналогично устранены тестовые утечки для STOP и отменённого START. Не изменена производственная функция `database.close_db`.

Число модулей и набор подтверждены запуском 30.11.2026. Дополнительно выполнить `py_compile`, `git diff --check` перед закрытием. Физическое испытание, сквозная эмуляция точной сборки BOT+ESP и полный репозиторный CI **не выполнялись; release HOLD**.

## Следующий исполнимый участок

Доказательный путь независимой разрядной/пусковой диагностики на реальной паре протоколов (определённая методика, uncertainty, измерение температуры и доказанные условия сравнимости), без использования одного Ri, CCA, Imin или зарядного Ah в качестве суррогата. Подключать фактические измерения только после их проверки — не моделировать их как реальные результаты. Затем полная эмуляция RD6018 BOT+текущая ESPHome, независимая проверка реакции на стоп, и только отдельно авторизованный физический релиз node104.


**Final P4 operator route verification correction, 30.11.2026:** Last source-only safety refinement rejects `/battery_pair` when the charge-controller owner is missing or truthy-active, not only on exact Boolean `True`. New regression `test_missing_charge_owner_refuses_to_append_independent_pair` verifies no registry write under missing owner. Windows HOME-PC exact 15-module comprehensive cohort rerun on this final source: **206 passed, 70 subtests passed, pytest RETURN=0, only MainThread, process exited 0 (103.71s)**. Earlier 205/70 in this document is the predecessor run before the extra missing-owner test; it is not the final count. `tests/test_d08_functional_pair_operator.py` separately **23 PASS, exit 0** after the change. All remaining release/physical constraints stated above unchanged.
