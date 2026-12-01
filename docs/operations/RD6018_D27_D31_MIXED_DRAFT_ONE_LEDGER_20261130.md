# RD6018 / D27–D31 — единый источник черновых смешанных рецептов и экспозиции

**Статус:** SOURCE-ONLY / PREVIEW / NO HARDWARE ADMISSION (30.11.2026). Код не содержит нового исполнительного владельца, не подключает BW600 и не меняет физические параметры RD6018 или ESPHome. Физическая A1–A7 приёмка BW600-FX/XH-CDC-MK остаётся OPEN.

## Причина работы

В научной ветке `E:/CODEX/Pb-Research` (D27–D31) кандидат единого рецепта заряд → разряд → заряд существовал, но штатный парсер `parse_recipe` преднамеренно не распознавал `load_*`; семь из четырнадцати исследовательских сценариев D31 останавливались до журнала. Второй исполнитель и отдельный журнал разрядной части запрещены каноном. Исправление переносит **только чистую модель и проверку одного бюджета** в существующую архитектуру без активации выходов.

## Разделение модулей

| Компонент | Единственная ответственность |
| --- | --- |
| `runtime/discharge/recipe_draft.py` | Нормализует черновые `load_cc/load_cp/load_cr`, бумажные D19 I/P/локальные ограничения и требует шаг `off` на каждой границе смены силового режима |
| `runtime/charge/programs/recipe_schema.py` | `parse_recipe(...,allow_load_draft=False)` по умолчанию **отклоняет** `load_*`. При явном флаге создаёт `Recipe(draft_only=True)` со старым неизменным SHA256 digest |
| `runtime/charge/programs/recipe_dispatch.py` | Может сформировать **лишь чистое предложение** `ActionProposal` для черновика; исполнительные сетевые/аппаратные пути не добавлены |
| `runtime/charge/programs/recipe_preflight.py` | Явно запрещает **весь** черновик, включая случай ручного создания Recipe и подмены `draft_only=False` |
| `runtime/discharge/mixed_budget.py` | Из НИР D28: раздельная зарядная и разрядная верхняя оценка `Ah/Wh`, сопоставление phase/action с единственным текущим proposal |
| `runtime/discharge/mixed_plan.py` | Из НИР D29: immutable `MixedPlan`, `DualOff`, проверка identity/digest/последовательности, `reserve_persisted/settle_persisted` без собственного хранилища |
| `runtime/charge/strategy/recovery_budget_ledger.py` | Необязательное типизированное `BudgetPlan.mixed`, `OffSettlement.dual`; прямой retirement смешанного протокола блокируется до отдельного принятого dual OFF |
| `application/recovery_budget_store.py` | **Прежний** единый append-only revision journal `recovery_budget_revisions`. Декодирует дополнительный immutable mixed-план и dual receipt, а reserve/settle вызывают те же общие gate wrappers. Никакой новой таблицы |
| `runtime/charge/evidence/reviewed_budget_plan.py` | История reviewed budget может хранить опциональный `mixed` с обратной совместимостью старого документа |
| `application/recovery_budget_binding.py` | **Отдельный производственный запрет**: `mixed_budget_production_requires_A1_A7`; наличие валидного review/digest не разрешает физическое исполнение |
| `tests/test_d27_mixed_recipe_budget_preview.py` | Постоянный тест собственного пакета, не зависящий от установленной НИР на HOME-PC |

## Безопасность

Параметры `load_cc/load_cp/load_cr` и их бумажные границы из D19 являются **кандидатом DK V2.0.5**, а не доказанными возможностями конкретной BW600-FX. Физические пределы I/P, точность токовой полярности и автономное срабатывание cutoff остаются неподтверждёнными. Интерпретировать нормализованные поля как реально загруженную уставку нельзя.

Каждый mixed шаг `SET` или `LOAD` окружён **логическими** `OFF`. Эти OFF не равны физически верифицированному отключению обеих сторон; при настоящем устройстве потребуются `RD OFF`, `BW OFF`, доказанная непроводимость XH и положительная отдельная процедура допуска. Текущий `DualOff` хранит лишь объект, поставленный будущим независимым владельцем и проверяемый по абсолютным монотонным временам, направлению, границам stop latency и идентичности операции. **Реальный физический producer не создан.** Ложно/неполно подтверждённый OFF приводит к INVALID/HALT, не к реконструированному PASS. Reconnect/повторный START или re-parse не сбрасывают журнал.

При любом штатном производственном вызове `parse_recipe(...)` без `allow_load_draft=True` действие `load_*` отклоняется; `inspect_recipe` отклоняет любой смешанный проект, а `check_budget_binding` отдельно отклоняет mixed budget даже после его сериализации в reviewed. Не создавался второй контроллер, отдельный ExecutionPort, новый writer, драйвер нагрузки, USB/Tuya сокет, фоновые timers или автоматическое включение.

Разряд остаётся межблокированным до доказанных A1–A7 для самой FX/XH и полного BOT+ESPHome+BW стенда. `retire_program` из источника смешанной последовательности **явно запрещён** до реального dual physical OFF owner; его нельзя выполнить старым одиночным OFF receipt.

## Тестовая граница

Первоначально локальная НИР D31 показала **7 passed / 7 failed** по отсутствию поддержки смешанного budget plan. После port D27–D29 **D31 14/14 PASS**. NIR D27 parser tests **21/21 PASS**. Сценарии D27/D28/D29/D31 и постоянный локальный test `test_d27_mixed_recipe_budget_preview.py` проверяются дополнительно вместе с исходными зарядными рецептами, журналом и safe STOP.

Это **только software/read-only acceptance**. Тестовые DualOff и предложения load не являются доказательством фактического BW600-FX или установки ESP; полная парная эмуляция конкретных версий BOT/ESPHome и аппаратная приёмка не проводились. Текущее `node104`, ESP и физический RD6018 не затрагивались.


## 30.11.2026 — независимая программная приёмка D27–D31

Исправлен несоответствующий текущему API локальный тест `tests/test_d27_mixed_recipe_budget_preview.py`: прежняя версия использовала несуществующие конструкторы `ScopeLimits`, `StepDecision`, `ExposureReservation`, `DualOff`, устаревший интерфейс SQLite и несуществующую функцию сериализации. Новая версия не ослабляет проверки: настоящие `Recipe`/`BudgetPlan`/`ElapsedBounds`/`OffSettlement`, проверка идемпотентности, конкурентных резервирований, ошибочного dual OFF, stale/replayed-ссылок, идентичности рецепта, восстановление исходного журнала и отказ `load_*` в production.

Доказательство независимости от предшествующего незакоммиченного D08 WIP: исполнен `git archive HEAD` и в отдельный временный чистый каталог поверх архива наложены **только двенадцать точно проверенных staged файлов** D27–D31 (из Git index, не из рабочей директории). Windows Python исходного проекта, тестовый набор из 15 модулей D08/D27/D32, прежнего Recipe Studio/ExecutionPort и ESPHome: **96 passed, 76 subtests, pytest exit 0**, временный каталог удалён. Общая регрессия текущей локальной ветки до изоляции: **270 tests, 245 subtests, exit 0, только MainThread** (24 модуля). Отдельная исследовательская NIR D27–D31: **61 passed**, первоначально неопределённая проверка завершилась ошибкой сборки тестового файла; она не считается PASS.

Это source-only интеграция в **единственный существующий SQLite revision journal**, а не cryptographic/hash journal и не новый владелец. `allow_load_draft=False`, `inspect_recipe(...)` и `check_budget_binding` по-прежнему исключают исполнение mixed-нагрузки. Никакой A1–A7, физической OFF-метрологии или full firmware-binary A6 этим набором не установлено.


## 2026-12-01 scientific composition correction

A D27 mixed `off->load->off->set` preview is **a hardware-control order only**, not a scientifically valid battery-service program. Its opening load cannot be interpreted as measured full capacity if starting SOC is unknown, and a subsequent charge alone cannot establish recovery effectiveness. Reviewed optional Qout must be preceded by a complete charge and REST **before each** test; treatment must be justified by diagnosis; serviceable batteries must receive an independent final charge after load. The mixed draft remains source-only/HOLD, and exposure/dual OFF ledgers D28/D29/D31 are not SOC evidence. Current correction: `RD6018_D08_D18_D27_D32_SOC_METHOD_CORRECTION_20261201.md`.
