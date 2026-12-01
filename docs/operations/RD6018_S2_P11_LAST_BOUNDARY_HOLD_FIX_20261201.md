# S2 — реальная исполнительная граница P11: запрет смешанного пакета и честный HOLD

Дата: 2026-12-01; исходный HEAD `78377609`.

## Скрытый обход проверки перед ExecutionPort

В `application/native_budget_runtime_interlock.py::enforce_native_runtime_interlock` существовал ранний выход по `actions.get("p11_diagnostic_pause") is not None`. Сам P11-диспетчер в `ExecutionPort.execute_controller_actions` отдельно проверял допустимость OFF-only пакета, однако общая **последняя граница** проверки Native числового RECOVERY обходилась только по наличию маркера P11, даже если пакет дополнительно содержал `set_voltage`, `set_current`, `turn_on`, `verified_enable_transition` или `desulf_verified_current_reduction`. В штатном порту такие пакеты позднее переходили в emergency OFF, но проверка цифровой/научной привязки и карантин проходили не по единому канону. Исправление не добавляет новый guard или иной владелец: уточнено существующее условие. P11 проходит напрямую **только** при наличии `turn_off=True` и отсутствии потенциально энергизирующих действий. Любой смешанный пакет проверяется через существующий current-review Native interlock, который инициирует проверенный OFF, sticky quarantine и отказ перед запуском пакета. Чистый штатный P11 OFF остаётся доступен, даже при отсутствии базы реестра, так как защитное выключение никогда нельзя ставить в зависимость от SQLite.

## Статус открытого бюджета

В `application/desulf_persisted_review_source.py` после сверки рассмотренных операций с текущим журналом результат с `inventory.status=HOLD` и `pending_ids` ранее ошибочно получал `status=REVIEWED_ONLY`. Хотя `pending_exposure=True`, `may_actuate=False` и `REASSESS_OFF` уже обеспечивали запрет, позитивная формулировка статуса вводила в заблуждение интерфейс. Теперь любая `inventory.status=HOLD`, включая pending, передаётся наружу как **HOLD**, с `pending_exposure=True`, `disposition=REASSESS_OFF`, прежними `spent/unspent` и идентификаторами pending. Это не открывает физический numeric Native RESERVE и не заменяет независимую проверку OFF/REST.

## Испытания и границы

Добавлены тесты реального Python `execute_controller_action_batch` + VirtualESP с токоведущим R18 и инъекциями P11+SET_U, P11+SET_I, P11+ON, P11+verified transition, P11+current reduction: у каждого — одна команда OFF, ноль V/I/ON и sticky quarantine. Чистый P11 OFF вызывает существующий исполнительный путь без дополнительной проверки SQLite. Добавлен тест, что persist-review source выставляет HOLD для pending.

Целевой набор: **74 tests PASS /63 subtests PASS**. Объединённая регрессия P11/D08/MAIN/D18/D19/BW600/D32/START/Virtual RD6018+ESP/edge lease: **287 PASS /283 subtests PASS**; `git diff --check` PASS.

Нет изменений физических setpoint bounds, ESP 900s dead-man, 5s safety polling, первой стадии MAIN, аппаратной коммутации и hardware admission. Никаких команд реальным node104/RD6018/ESP/BW600/XH не посылалось. После этого исправления S2 всё ещё **не физически допущен**: независимый сквозной upper-bound through-OFF и метрологический REST для следующей числовой операции не получены. Цель следующего функционального спринта: S3 реальный установленный firmware identity read-only и сквозной исполнительный факт, затем безопасное внедрение RD-only функциональности по текущему владельцу без второго контроллера.
