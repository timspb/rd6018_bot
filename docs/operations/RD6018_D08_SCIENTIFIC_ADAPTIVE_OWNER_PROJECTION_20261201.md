# D08 — адаптивный DESULF P01–P12 внутри существующего владельца стадии

**Дата:** 2026-12-01; исходный HEAD `843f8564`. Приоритет — практическая научно-программная реализация, без расширения аппаратных блокировок и без второго execution owner.

## Реализовано

До данного среза чистый `runtime/charge/strategy/adaptive_desulf_sequence.py` принимал reviewed alternatives и один `BudgetLedger`, но рабочий `run_charge_session_tick` не мог показать его результат. Теперь добавлен отдельный модуль `runtime/charge/evidence/desulf_adaptive_projection.py` с типизированным `DesulfScientificSnapshot` и функцией `project_current_desulf_science`. Действующий `runtime/charge/runtime/recovery_scaffold.py::apply_desulfation_authority_tick` выполняет анализ внутри того же stage-owner и добавляет `desulf_scientific_candidate` в **те же** `actions`, а `application/charge_session_tick.py` включает его в существующий `recovery_shadow.trace_point`. Никаких новых исполнительных портов, журналов, планировщиков и setter-ветвей нет.

Результат различает `CANDIDATE`, `OBSERVE`, `REASSESS_OFF`, `REST_OFF`, `FINISHED`, `STOP`, научное правило P01–P12, причину и заранее рассмотренную альтернативу. Положительные предложения помечены `may_actuate=False`, `source=SYNTHETIC_OFFLINE`, `live_input_qualified=False`. Во входах проверяется полная текущая привязка исследовательского снимка к session_id, battery_id, review_id, recipe_scope, pinned Native recipe digest и однозначной фазе DESULF. Если чего-либо не хватает — никакого положительного кандидата. Это научный вывод в действующей трассе, **не** разрешение Native physical RECOVERY START, физическое повышение U/I, новый числовой рецепт или независимая команда OFF.

Исправлен обнаруженный функциональный дефект последовательного планировщика: проверка непустого набора альтернатив раньше P04/P06 ошибочно давала P05 при уже достаточной функции или завершённой фазе. Теперь существующая каноническая таблица P01–P12 имеет приоритет: P04 завершает метод с `FINISHED` без новых воздействий; P06 требует `REASSESS_OFF` без новых воздействий. Отсутствие альтернатив только при поиске *следующей* операции по-прежнему даёт P05.

## Фактическая программная проверка

Виртуальная Native-пара с точно совпадающими текущими review, session, battery и recipe запускает настоящий `run_charge_session_tick`: предложение P09 появляется в `actions.desulf_scientific_candidate` и исходной трассе, а автоматические `set_voltage` и `turn_on` не добавляются. При неверной сессии, батарее, digest, утраченном или невалидном бюджете позитивного кандидата нет. Регрессия интеграции с DESULF, P09/P11, Native, MAIN/MIX, START, VirtualESP: **269 passed, 201 subtests passed**, 0 failures; `git diff --check` PASS.

## Границы и следующий функциональный срез

`DesulfScientificSnapshot` сейчас подаётся **только явно синтетическим источником**, а не производственным review/физическим реестром; данные из текущей библиотеки батарей автоматически ещё не собираются. Это намеренная граница: нельзя выдавать вручную собранный научный candidate за физически исполнимый Native budget. Дальше — чтение актуальных заранее рассмотренных альтернатив и квалифицированного результата REST через существующую append-only запись и budget SQLite, в том же stage-owner. Только после квалификации реального независимого физического cutoff можно разрабатывать положительный production RESERVE/ON. Lease 900 s, Safety, ExecutionPort, Native quarantine и XH-CDC-MK HOLD не менялись. Node104, ESP, HA, RD6018 и силовые цепи не затронуты.
