# D08 — сохранение последовательности экспертно рассмотренных P09/P11 в реестре АКБ

**Дата:** 2026-12-01. Исходный HEAD `df2243aa`. Работа с кодом и изолированной тестовой SQLite, без подключения физического RD6018.

## Функциональная реализация

В существующую `runtime.charge.evidence.service_assessment.ServiceReviewEvidence` добавлено факультативное `reviewed_desulf_alternatives: tuple` (по умолчанию пустое). Формат единый с научной методикой D12.10 и существующим `RecoveryMethodContext`: упорядоченная последовательность `ReviewedAlternative(alternative_id, target: DesulfationTarget | None, evidence_reference)`. Именно редакция экспертной записи — неизменяемая граница последовательности, а не вновь создаваемый исполнительный рецепт. `None` означает исследовательскую P11 диагностическую паузу с отдельно подтверждённым точным `p11_diagnostic_off_reference`, не автоматическое разрешение OFF.

Проверка вынесена в отдельный `runtime/charge/evidence/reviewed_desulf_alternatives.py`: строго типизированные, уникальные и непустые ID, обязательный независимый источник, конечные положительные U/I только в пределах всех рассматриваемых фаз DESULF, общего бюджета и самой научной области, независимый P11 reference и наличие review method/domain/budget. Дефолтных чисел не добавляли. Невозможно внести целевой U/I больше допустимого и назвать это экспертной альтернативой. Бывшие документы без этого поля по-прежнему читаются и работают; списки десериализуются в типизированные immutable tuples, неизвестные поля/структуры отклоняются.

`battery_registry.record_service_review` уже сериализовал весь `ServiceReviewEvidence` через стандартный `asdict`, поэтому **не добавлялась отдельная таблица, writer или миграция**. `battery_registry.latest_service_review` дополнен только декодированием новой последовательности. `application/desulf_persisted_review_source` в исходной существующей трассе DESULF теперь сверяет `alternative_id` с единым консервативным `BudgetLedger.entries`, сообщает `reviewed_alternative_ids`, `spent_alternative_ids`, `unspent_alternative_ids` и `independent_rest_comparable=False`. Незавершённая резервация уже считается использованной; не обнуляется из-за рестарта/неподтверждённого OFF.

**Важно:** `unspent_alternative_ids` означает **только** неиспользованные в бюджете ID, но не разрешённые исполнительные цели. `may_actuate=False`, `next_numeric_exposure_authorized=False`, `live_input_qualified=False`. Не выполняется автоматическая выдача U/I, резервация, переключение стадий или повторный ON. Для реализации полного научного P01–P12 нужен независимый REST/comparability и реально подтверждённый continuous physical through-OFF budget; это отдельный незавершённый функциональный этап. Нельзя считать отдельные показания Native R18 или ток/напряжение подтверждением изоляции и непрерывного OFF.

## Проверка

Тесты новых типов и реального SQLite append-only roundtrip, ошибочных/дублированных/внепредельных кандидатов, диагностической паузы без P11, отсутствующих методики/бюджета, несогласованного документа; текущий read-only binder сравнен с полной фазовой Native бюджетной программой и synthetic pending reservation. Совместная регрессия D08/Native/DESULF/P09/P11/MAIN/MIX/START/VirtualESP/Telegram: **279 passed, 216 subtests passed**, `git diff --check` PASS.

## Продолжение

Следующая работа — дополнять **уже существующую** запись экспертной оценки сопоставимым функциональным результатом и квалифицированным независимым REST, связывая всё с единственным P01–P12 planner по текущей ревизии без второго владельца. Отдельно нужны модельные MAIN/FINISH и исходно совпадающий полный BOT+ESP dry-run. Реальный Native numeric RESERVE по-прежнему HOLD; Safety/ExecutionPort/900 s lease/XH quarantine не изменялись. На node104, HA, ESP, RD6018, BW600 физических операций нет.
