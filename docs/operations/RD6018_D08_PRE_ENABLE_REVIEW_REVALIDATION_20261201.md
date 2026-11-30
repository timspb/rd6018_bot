# D08 — повторная проверка RECOVERY непосредственно перед первым Output ON

Дата: 2026-12-01. База `ae89b9e3`. Локальный HOME-PC `E:/CODEX/rd6018_bot`. Научный источник `E:/CODEX/Pb-Research`, методика D12.10–D12.12. Работа только с исходниками и виртуальным полигоном.

## Практическая проблема

В существующем `application/start_transaction_service.py::start_profile_transactional_result` экспертная оценка RECOVERY/CONDITIONING проверялась до подготовки отдельного кандидата и канонического `START_PENDING`. Между этой проверкой и `ExecutionPort.enable()` находились подготовка рецепта, проектирование, запись/чтение pending, перенос состояния на live-контроллер и сверка проекций. Привязанную к конкретной сессии запись `battery_service_reviews` мог заменить независимый оператор в этот промежуток. Старый START продолжал бы путь к физическому ON, полагаясь на уже устаревшую проверку.

## Исправление через единственного START owner

В том же `start_profile_transactional_result` после успешной сверки live/candidate и уже записанного `START_PENDING`, **до** `build_start_execution_intent` и `port.enable`, вызывается существующий `application.start_service_review.revalidate_bound_service_review(live_controller)`. Эта функция сравнивает точную неизменяемую привязку текущей сессии к battery/intent/profile/capacity/condition/scope и текущему review ID в исходном SQLite. Если ревизия устарела, условия изменились, источник недоступен либо новая оценка запрещает заряд, выдается отказ без submit команды ON. Срабатывает прежний `except` для pre-enable состояния: `live_controller.stop(clear_session=False)` и атомарный rollback `START_PENDING` в исходные байты, без инициирования emergency OFF. Нет второго исполнителя, новой БД, новых latch/lease/clock и изменения разрешённых U/I.

Обычный NORMAL/DIAGNOSTIC и неподписанный старый session binding сохраняют исходный контракт revalidation (ответ `None`). Для RECOVERY с числовым экспериментальным доменом прежний `numeric_domain_budget_not_executable` по-прежнему запрещает START, и это изменение не становится разрешением. Новый контроль закрывает установленное окно до вызова `port.enable`, но **не** утверждает атомарность между SQLite ревизией и физической транзакцией ON — будущий положительный допуск числового эксперимента потребует привязки физического исполнителя к долговечному бюджетному разрешению без TOCTOU.

## Проверка

В `tests/test_start_transaction_service.py` сценарии проверяют отказ и восстановление идентичных исходных байтов после `START_PENDING`, отсутствие `enable`/OFF/карантина и порядок `review -> enable` с одними и теми же pending-байтами. `tests/test_d08_service_admission.py` проводит реальную замену экспертной записи в изолированном SQLite после подготовки pending: новый review ID принят регистром, прежняя сессия не включает Output, pending отменён. Неполные/недопущенные RECOVERY и обычные рабочие программы сохраняют прежние условия.

Расширенный регрессионный прогон 22 модулей (START, admission, Native, P09/P11, виртуальный RD6018 и физический ExecutionPort): **234 passed, 107 subtests passed**, 0 failures, завершение exit 0. `git diff --check` PASS. Не проверялось физическое исполнение на node104; RD6018, ESP, HA, firmware, реальные setpoints/Output не затрагивались.

## Дальнейший функциональный этап

Устроить **не программную декларацию**, а обязательное `RESERVE` существующего durable `recovery_budget_revisions` до первой реальной экспозиции ON, доказать консервативный upper bound времени до OFF, учитывать весь Native маршрут вплоть до Storage и доказанный terminal Output OFF. До этого числовой RECOVERY остаётся HOLD; не выводить `ready` из наличия заполненного reviewed JSON, измеренной единичной задержки OFF или тестового callback.
