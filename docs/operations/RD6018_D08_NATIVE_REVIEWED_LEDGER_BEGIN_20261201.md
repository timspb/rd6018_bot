# D08 — долговечный Native Budget BEGIN в существующем журнале, без допуска Output ON

Дата: 2026-12-01; исходный HEAD `9c994f91`. Фактический результат: внутренний SQLite путь `application.recovery_budget_store.create_reviewed_budget` теперь поддерживает **проверенную начальную запись полного Native research budget**. Никаких изменений алгоритма заряда, физического исполнительного порта или числа допустимых START.

## Реализация

`application.recovery_budget_binding.check_budget_binding` сверяет с текущей записью реестра батареи строго ту же session ID, battery ID, review ID, версионированный Native рецепт/его digest, химию, intent, программу и фазы из `reviewed_budget`. На Native ветке проверяется **полный** набор возможных стадий `native:PREP`, `MAIN`, `DESULFATION`, `MIX`, `SAFE_WAIT`, `COOLING`, `STORAGE`, ровно один канонический DESULF, существующие физические химические/электрические ceiling для фаз и программы; для DESULF домен не может отличаться от reviewed научного домена. Отсутствие хотя бы одной стадии/посторонний фазовый идентификатор/нарушение потолка не считаются полным планом. Успешная проверка означает только `complete_reviewed_native_plan_source_only_not_executable` — **не право на запуск или ON**.

Далее прежний `application.recovery_budget_store.create_reviewed_budget` с `BEGIN IMMEDIATE`, единой БД `battery_service_reviews` + `recovery_budget_revisions` и durable commit умеет сохранять эту версию без отдельной таблицы и без второго execution owner. Повторный BEGIN по тому же review ID и устаревшие ревизии отклоняются. **Ограничение:** BEGIN занимает активную бюджетную сессию батареи до корректного терминального retirement; не следует автоматически писать его из Telegram `/p11_plan`, из обычного START или из offline просмотра. Пока этот внутренний API доступен только для будущего сквозного интеграционного этапа START с настоящими initial-OFF evidence, monotonic origin и терминальным settlement. Все искусственные origin/OFF из тестов строго синтетические и никогда не должны переноситься в production.

`reserve_reviewed_budget` **явно отклоняет** любой Native RESERVE с `native_budget_physical_reservation_not_executable`, до попыток списания или изменения revision, даже когда его source BEGIN сохранён. Прежний step SET маршрут не меняется. Статус Native `numeric_domain_budget_not_executable`, `native_budget_phase_coverage_unestablished` для production и неограниченный Storage по-прежнему HOLD: у нас нет приёмочного доказательства независимого through-OFF верхнего предела и обеспечения терминального OFF. BEGIN не «подписывает» безопасный заряд.

## Контроль

Изолированный SQLite: сохранение полного 7-фазного плана, повторное чтение с identity и revision, отказ второго BEGIN, отказ Native RESERVE без записи, отказ ревизии после superseding review, отказ неполного плана и гарантия, что реальный `review_automatic_start` не пропускает числовой RECOVERY. Совместные тесты на Windows, включая действующие step ledger, P09, P11, Native interlock, START и full-stack VirtualESP: **190 passed, 119 subtests passed**, 0 failures, `git diff --check` PASS.

## Практическая граница и следующий шаг

900-секундный ESP safety lease нельзя засчитывать как гарантированную длительность эксперимента: при штатном обновлении он возобновляется, а при неисправной Modbus OFF-записи не гарантирует прекращение электрического воздействия. Нельзя выдавать измеренную задержку Native R18 или `timeout` в Python за worst-case physical OFF. Для строго конечного физического времени воздействия нужна независимо действующая цепь прекращения питания на нагрузке с подтверждаемой реакцией на отказ Modbus, либо физически эквивалентное доказательство на существующей аппаратуре. После появления приёмочного независимого bounded through-OFF owner: включить existing durable reserve в сериализованный START **до первого ON**, покрыть повторные входы каждой Native фазы, обработать crash/reboot без сброса времени и завершать experiment Output OFF без бессрочного STORAGE. Не включать числовой режим до этой проверки.

Действия выполнены исключительно в локальном checkout HOME-PC. Node104, HA, ESP, firmware, RD6018 и силовая схема физически не затрагивались.
