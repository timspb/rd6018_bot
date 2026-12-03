# D34.12 — D18 CAPACITY → оригинальные Step → новый полный модельный заряд и научная оценка

03.12.2026. Только source/virtual; основание main ff57d873 (D34.11/PR201, GitHub CI SUCCESS). Авторитетная НИР: CURRENT_CHECKPOINT, PRACTICAL_WORKFLOW, PRACTICAL_CHARGE_DECISIONS, PRACTICAL_CHARGE_OBSERVABILITY, PRACTICAL_RECOVERY_METHODS, PRACTICAL_DISCHARGE_PROGRAMS, PRACTICAL_SERVICE_DECISIONS (D14), PRACTICAL_OUTCOME_ASSESSMENT, INTEGRATION_RD6018, BW600_INTEGRATION_CONTRACT.

## Функциональный результат

Добавлена рабочая положительная композиция через существующий original D18 SequencePlan/SequenceCursor под единым START/trace:

Первичная диагностика → Native NORMAL (original MAIN) → original D08 manufacturer FINISH → original D063 REST → original D18 CAPACITY FULL → один или несколько model-bound, version-pinned original Step SET/OFF под существующим ExecutionPort → полный повторный Native NORMAL и original D08 manufacturer FINISH → квалифицированный original D063 REST → второй оригинальный D18 CAPACITY FULL → итоговый штатный Native NORMAL/FINISH → оценка/распоряжение.

Вместо искусственного глобального запрета STEP между двумя полными зарядными посещениями реализована локальная typed D18 проверка точного CAPACITY→Step*→Native участка. Реально выбранные Step имеют версионированный immutable recipe, завершающую оригинальную команду OFF, ограничения stage wall/current/voltage, проверку новых регистрационных и hardware фактов на каждом исходном tick. Несколько реальных посещений одного Step поддерживаются исходным D18 max_visits + общими бюджетами; оригинальный runner и отдельный durable stage/visit path используются каждый раз, без внешнего цикла. Аналитическое GOAL_REACHED/PLANNED_DOSE допустимо только при оригинальном terminal R18 OFF, а NO_EFFECT не становится разрешением ещё одного зарядного MAIN. Положительные sample cases в тестах не объявлены универсальным обязательным КТЦ.

### Оригинальный аппаратный владелец, без второго исполнителя

Обычный postload Step ограничен исходной модельной NORMAL MAIN рабочей точкой из существующего original main_targets, помимо recipe/stage/hardware caps: GENERIC Step не может превращаться в нерассмотренный высоковольтный DESULF. Для высоковольтного восстановления необходим отдельный оригинальный reviewed recovery method/budget. Не добавлены универсальные новые уставки.

Перед **каждым** физическим SET после D18 разряда original paired RD/BW/XH owner через existing charge_path.prepare выполняет XH CLOSE и проверяет BW OFF, RD OFF и подтверждённую готовность charge-path. Первый tick может вернуть PENDING; Step не вызывает SET до следующего положительного физического readback. При активном Step каждый tick проверяет paired_owner.read_charge_path (RD R18, BW OFF, XH closed, safety/current freshness); при потере XH немедленно original paired STOP/physical OFF. Чисто research слой не управляет контактором. Для программ без D18 paired owner не требуется. После Step оригинальный recipe runner реально завершает все SET/WAIT/OFF и выдаёт independent execution-port-off witness, который оригинальный D18 сохраняет в stage history.

Новое read-only policy runtime.charge.programs.research_postload_step проверяет, что после предыдущего оригинального CAPACITY FULL с независимыми RD/BW/physical load OFF и throughput receipt ВСЕ промежуточные оригинальные Step имеют D18 COMPLETED, фактический terminal OFF и соответствие exact named Next Native. Тот же проверенный факт используется при создании следующего независимого MAIN segment (исправление D34.10c) и при снятии оригинальной manufacturer FINISH Step-selection (D34.11). Ни аналитический RESET, ни Stage name, ни unverified OFF не разрешают расширить Iset.

### Научная оценка результата, без объявления причинности

Новый чистый расчёт runtime.discharge.capacity_effect_assessment потребляет **исключительно** обоснованные независимым источником абсолютные погрешности Qдо/Qпосле и заранее заданные критерии значимого gain/loss. Значимый прирост требует DeltaQ - (e1+e2) > threshold; ухудшение требует DeltaQ+(e1+e2) < -loss; практическая эквивалентность требует полностью лежащий внутри заданного диапазона uncertainty-interval. Иначе UNKNOWN/INDETERMINATE. Не вводятся универсальные электрохимические границы, не используется RMS для коррелированных неопределённостей без доказательства. Без independent uncertainty или при несопоставимой T/REST/CC подготовке результат сохраняется, но эффекта не объявляется.

application.research_intervention_trace связывает только положительно зарегистрированные original Step recipes и фактические terminal OFF со второй CAPACITY. История сохраняет recipe digest, visit, physical OFF и имеющуюся каноническую exposure (не новую метрику). В любом результате explicitly causal_recovery_proven=false, functional_sufficiency_proven=false, long_term_retention_proven=false: измеренный прирост Q после воздействия НЕ доказывает устранение сульфатации/причинность/срок службы.

### Границы

- Выбранный пользователем pinned Step в виртуальном маршруте — **ограниченное экспериментальное воздействие**, НЕ автоматически признанный DESULF или MIX. Доказанное химическое восстановление не выводится из выполнения recipe, elapsed, дозы или FULL CAPACITY. Для собственно DESULF/MIX остаётся обязательной отдельная модельно/диагностически обоснованная admission через уже существующего оригинального reviewed recovery budget / MIX owner. Не менять физические лимиты и не внедрять новые химические уставки.
- Принятый до этого original D34.11 FINISH per visit сохраняет отдельные Step journals/edge ARM+CLEAR; текущая самостоятельная Step программа не отменяет watchdog или прежнюю модельную безопасность.
- D18 имеет программу max_total_s, max_transitions, stage max_s/limits; Step* положительно проверяются как последовательные visits, вне D18 нет scheduler/сессионного owner.
- BW600/XH A1–A7 НЕ ПРИНЯТЫ. CASE-002/node104/ESP/safety lease900s не трогались. Синтетическая физическая проверка не заменяет acceptance hardware/metrology, не доказывает пригодность АКБ.

## Воспроизводимая приёмка

tests/test_d34_postload_step_composition.py использует реальный original durable Step ExecutionPort и D18 FULL/paired XH, original D08 FINISH and D063 REST, проверку двух разрядов, повторных модельных зарядов, session identity и запись промежуточного Step. Негативная инъекция XH OPEN в активном Step вызывает original stop и OFF без следующего SET. Нарушение Step OFF, незавершённый Step, отсутствующее BW OFF или PARTIAL CAPACITY не даёт нового guard-epoch/retirement FINISH. tests/test_d34_capacity_effect_assessment.py доказывает gain/loss/equivalence/unknown по D14 uncertainty interval, а не по магическому SOH.

Проверки на Python 3.10/3.11/3.12 GitHub CI и commit фиксируются в NIR handoff после merge.
