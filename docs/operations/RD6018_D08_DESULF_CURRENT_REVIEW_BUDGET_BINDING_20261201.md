# D08 — реальная привязка текущей экспертной оценки и Native-бюджета к DESULF

**Дата:** 2026-12-01; исходный HEAD `db90ee54`. Это source-only интеграция с существующим владельцем стадии, а не разрешение физического RECOVERY.

## Реализация

`application/desulf_persisted_review_source.py::inspect_current_desulf_review` — отдельный модуль read-only связывания. На каждом DESULF-тике с уже привязанной Native-экспертной оценкой он проверяет актуальность `SessionServiceReview`, точный immutable pinned `NativeRecipeSessionSelection`, идентичность текущих session ID / battery ID / intent / profile / recipe scope, затем читает **существующую** `battery_registry.latest_service_review` и прежний `application.recovery_budget_store.read_budget`. Сверяет текущий review ID, intent, принятую RecoveryReview, numeric domain, полный `ReviewedBudgetPlan.bind(identity)`, `BudgetLedger.reviewed`, immutable plan, revision, invalid/halt/retirement/pending, inventory фаз Native.

Полученный результат `desulf_persisted_review` передаётся существующим `application/charge_session_tick.py` непосредственно в прежние `actions` и `recovery_shadow.trace_point`. Полезные поля: актуальность источника (`REVIEWED_ONLY` или `HOLD`), `review_id`, `budget_revision`, `pending_exposure`, факт сохранённой независимой причины P11 и конкретная причина непригодности для следующей операции. Если ongoing RESERVE не завершён документальным OFF, выдаётся `REASSESS_OFF`, но это **не команда** и не разрешение на следующий физический ON.

Поскольку исследовательские числовые альтернативы P09/P11 ещё не сохраняются как полный типизированный список в `ServiceReviewEvidence`, а независимая физическая непрерывная временная граница отсутствует, этот источник **намеренно не производит новые положительные CANDIDATE/SET**. Поля `may_actuate=False`, `next_numeric_exposure_authorized=False`, `live_input_qualified=False` всегда. Отдельная ранее созданная `SYNTHETIC_OFFLINE` модель остаётся самостоятельным тестовым производителем scientific-кандидатов; её нельзя переименовать в live и использовать вместо реального SQLite. Реальные записи review/ledger подключены к текущему владельцу впервые, но научная цепочка выработки полноценных production reviewed alternatives пока открыта.

## Приёмка

Тесты содержат точные текущие pinned session/review/recipe/Native plan, реальный формат восстановленного `BudgetLedger`, отклоняют stale review, foreign battery, invalid budget и unreviewed ledger. `run_charge_session_tick` проверен как фактический runtime маршрут: поле `desulf_persisted_review` обнаруживается в тех же actions и trace, дополнительных `turn_on` и `set_voltage` нет. Общая regression D08/DESULF/P09/P11/Native budget/MAIN/MIX/START/VirtualESP: **264 passed, 192 subtests passed**, `git diff --check` PASS.

## Границы и следующий шаг

Программа не получает независимое REST evidence и не производит новую физическую RESERVE. Для завершения адаптивного FULL DESULF требуется дополнить прежний service-review контракт валидируемыми списками отдельно рассмотренных альтернатив и подтверждённым функциональным сравнением; затем подать их в уже созданный чистый P01–P12 planner **без второго stage-owner** и сохранять расходование в том же бюджете. Следом — модельно-зависимый FINISH, BW600 программы и полный BOT+ESP dry-run. Реальный XH-CDC-MK, Runtime Safety, ExecutionPort, 900 s ESP lease и quarantine не тронуты; node104, HA, ESP, RD6018 не опрашивались и не изменялись.
