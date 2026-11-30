# D08 — независимая MIX-цель из реестра в реальном MAIN owner

**Дата:** 2026-12-01; исходный HEAD `f48a8e59`. Канон: строго модульный анализ, один контроллер, один ExecutionPort, нет универсального U/I и новых зарядных режимов. Основание: `E:/CODEX/Pb-Research/PRACTICAL_CHARGE_DECISIONS.md` D12.12 и `RD6018_RD_ONLY_FUNCTIONAL_MATRIX_20261130.md` A.4.

## Реализована сквозная прикладная функция

Уже существующий `runtime/charge/strategy/main_authority.py::decide_main_transition` принимал `mix_objective`, но работающий `application/charge_session_tick` и `runtime/charge/runtime/stage_authority` **никогда не передавали** его. Поэтому Ca/Ca/EFB не могли выбрать независимую обоснованную цель MIX. Добавлен отдельный модуль `application/mix_objective_binding.py::read_bound_mix_objective` (без таймеров, прямого оборудования, нового журнала и локального управления). Он берёт **текущую** неизменяемую запись из прежнего `battery_registry.latest_service_review`, сверяет батарею, химию, ёмкость, session_id, intent, review_id, scope, текущую snapshot revision, NativeRecipeSessionSelection и его digest. При устаревшей записи, ошибке БД или неподтверждённой цели возвращает `None`.

`ServiceReviewEvidence` теперь хранит типизированный `mix_objective` в существующей append-only записи `battery_service_reviews`. `record_service_review` отвергает несоответствие EFB/Ca/Ca химии и использование MIX-обоснования для NORMAL/DIAGNOSTIC. Старые записи без поля читаются как прежде. При десериализации `latest_service_review` использует ровно эту типизированную модель, не создавая новых норматива напряжения или тока.

Модуль `MixPurpose` явно разделяет `MIXING`, `EQUALIZATION`, `FINISH`. Первоначальный `MixObjective` без нового поля соответствует прежнему смыслу **MIXING** (обратная совместимость). Обоснование `EQUALIZATION`/`FINISH` можно зафиксировать, но оно **не открывает** переход MAIN→MIX: отдельные профильные методы и паспорта производителя должны быть разработаны отдельно. `established_for(profile)` отдаёт положительный результат только для независимой обоснованной цели `MIXING` на идентифицированной flooded Ca/Ca/EFB и при всех исходных подтверждениях. AGM алгоритм не менялся.

На каждом существующем MAIN tick, если активный профиль Ca/Ca/EFB, код читает цель из текущей записи и передаёт `mix_objective` через прежний `apply_authoritative_stage_tick` в прежний `apply_main_authority_tick`/`decide_main_transition`. Другая программа не запускается: при удовлетворённых уже существующих Native CV-tail и review выбирается имеющийся `AuthorityAction.ENTER_MIX`, затем старый владелец назначает цели, Safety и ExecutionPort отвечают за команды. При `None` решение остаётся `STOP_AND_DIAGNOSE` на соответствующей границе; а не свободное автоматическое повышение U/I. Числовой experimental RECOVERY остаётся под прежним `numeric_domain_budget_not_executable` и не получает аппаратного допуска от этого поля. У всех обычных режимов прежние уставки и protections сохранены.

## Software acceptance

Isolated real SQLite registry: запись/восстановление цели смешивания, сравнение native scope/digest/current ID, корректное изменение записи, отказ устаревшей/чужой, отдельные purpose EQUALIZATION/FINISH без исполнительного MIX. Actual `run_charge_session_tick` (виртуальный Native sample) передаёт зарегистрированную цель тому же stage-authority; pure `decide_main_transition` выбирает `ENTER_MIX` только с ней. Совместные тесты START, Native, P09/P11, DESULF, MAIN endpoint, BW600/XH, full-stack VirtualESP: **244 passed, 177 subtests passed**, 0 failures. `git diff --check` PASS.

## Оставшиеся задачи

Это реальная связь данных с работающим owner, **не завершённая методика**: нужно предоставить оператору понятный UI выбора одной из трёх целей и связи с конкретным manufacturer/model evidence без ручного JSON; отдельно закончить model-specific FINISH/equalization профиль и повторные независимые измерения SG, когда применимо. Адаптивный DESULF P01–P12, Native emulator-only budget, итоговая оценка эффекта и общий BOT+ESP dry-run не закрыты. Никакого физического деплоя/включения оборудования сейчас не выполнялось.
