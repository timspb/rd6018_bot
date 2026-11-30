# D18 / BW600 — составные программы разряда и циклирования (software-only)

**Дата:** 2026-12-01; исходный HEAD `cf6600ce`; исполнение на HOME-PC. Цель: practically usable modular program model for CYCLE/custom multi-step protocols without creating second actuator owner or substituting software claims for hardware acceptance.

## Реализация

Новый полностью отдельный чистый модуль `runtime/discharge/sequence.py` использует существующие `runtime.discharge.program.ReviewedProgram` и `runtime.discharge.stop_policy.Decision/Result`, не дублируя их логику. Композиция `SequencePlan` содержит отдельные этапы `DISCHARGE`, `CHARGE_REVIEW`, `REST_REVIEW`, каждый со стабильной рассмотренной ссылкой; `SequenceCursor` immutable и `inspect_sequence` даёт оператору следующий этап. Допустимая композиция требует ровно рассмотренных профилей той же АКБ и отдельной границы проверки между соседними разрядами. Есть явное ограничение количества разрядных попыток, отсутствие завершающего разряда без post-OFF review и невозможность одинаковых ID.

`complete_reviewed_step` принимает **только** внешний независимо доказанный dual OFF (RD + BW), actual physical load OFF и ограниченное through-OFF воздействие, отдельную приёмку следующего шага. Для CAPACITY обязательны прежние `Reason.ENDPOINT`, окончательный `Result.FULL`, уже доказанные существующим финализатором, без смешивания с частичным отчётом. Для PARTIAL/LOAD_TEST обязательны `Reason.COMPLETE` и `Result.PARTIAL`. `Reason.SAFETY`, `LIMIT`, `EARLY`, `CANCEL`, `DATA`, `INVALID` и предварительный `FULL_PROTOCOL_CANDIDATE` никогда не переводят цикл на следующий шаг. Этап CHARGE_REVIEW требует независимого завершения отдельно управляемого RD6018-алгоритма, REST_REVIEW — независимой сопоставимости/изоляции; выбор времени, уровня U/I и физическое исполнение этим модулем не осуществляется. Неизвестный физический OFF или потеря происхождения — терминальный `HOLD`/`STOP_AND_REVIEW`; никакого автоматического повторного ON.

Существующий `ExecutionPort` остаётся единственным исполнительным владельцем. Новый код не импортирует BW600 transport, ESP, Modbus, Telegram, HA, SQLite, sockets, timers, tasks, scheduler или system clock. В `SequenceDecision.metadata()` явно `may_actuate=False`, `physical_admission=EXTERNAL_SINGLE_OWNER_REQUIRED`. Никакой runtime acceptance реальной силовой нагрузки не утверждается.

## Изолированная программная приёмка

Тесты `tests/test_d18_discharge_sequence.py` моделируют полный составной маршрут `CAPACITY → внешне принятый заряд → REST → PARTIAL → REST → FINISHED`, ошибочную фазу, повтор/несоответствие cursor, отказ RD/BW OFF, неполное ограничение экспозиции, отсутствие независимой научной приёмки, ошибочные STOP-причины и неверный план. `tests/test_d18_discharge_offline.py` сохраняет отдельно принятые профили и интеграл Ah/Wh. Фокус D18: **35 passed, 88 subtests passed**. Объединённый набор D18 + RD6018/ESP Virtual model + D08 Native/START/MAIN/MIX/DESULF: **175 passed, 147 subtests passed**, `git diff --check` PASS.

Это не прошивочный ESP8266 бинарный эмулятор и не полный BOT+ESP+BW600-FX+XH-C DC MK hardware acceptance. Состояние реального BW600-FX, XH переключения, токового направления, local cutoff latency, reverse/backfeed/изоляции, уровня Kelvin и внешнего ETS по-прежнему A1–A7 = NOT_ESTABLISHED. Номинальные 900 s ESP lease и 5 s safety poll не изменялись. На node104, HA, ESP, RD6018, BW600, XH не выполнялись команды, не делался deploy.

## Следующий шаг

Привязать составную последовательность к **существующему** Session/ExecutionPort с единой атомарной блокировкой обеих силовых веток после физической A1–A7 квалификации FX и XH. Зарядный этап должен использовать текущий charge stage owner, а не новый мини-зарядник. Доработать model-specific MAIN/FINISH и финализацию отдельно на реальной АКБ, не подменяя физическую приёмку синтетическими отметками.
