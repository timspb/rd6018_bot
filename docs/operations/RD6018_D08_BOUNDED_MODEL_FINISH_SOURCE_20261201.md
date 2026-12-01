# D08 — ограниченный модельный FINISH: типизированная методика и консервативная STOP-стратегия

**Дата:** 2026-12-01. База `689726a1`, ветка `main`. Программный спринт, без исполнения на реальном RD6018.

## Устранён дефект представления результата

Ранее `ManufacturerFinishReview` присваивал `REVIEWED_MAIN_ONLY_COMPLETE` и `manufacturer_finish_complete=True` по одному факту принятия электрического MAIN endpoint. Это неверно: завершение MAIN инициирует **запрос OFF**, а не подтверждает, что физический выход действительно OFF и остаточная экспозиция учтена. Теперь статус `REVIEWED_MAIN_ONLY_ENDPOINT_OFF_PENDING`, `manufacturer_finish_complete=False`, `physical_off_proven=False`. Прежний terminal OFF и его владельцы сохранены. `charge_session_tick` использует скорректированный статус в существующей трассе, UI и `service_followup`. Независимый окончательный OFF не подменён ответом ESP или R18 без физической квалификации.

## Реализована отдельная конечная стратегия FINISH

Новый `runtime/charge/strategy/manufacturer_finish_program.py`: `FinishProgram` с **только явно рассмотренными** числовыми параметрами: Uset/Iset, физические верхние границы U/I/температуры, wall/possible-ON, cumulative Ah/Wh, порог конечного тока и необходимая длительность квалифицированной выдержки. Нет универсальных значений по Ca/Ca/EFB/AGM. Нет попытки вывести SoC/SG из окончания выдержки.

`FinishObservation` требует квалифицированной текущей стадии и сессии, свежих измерений, доказанного ON, действительно установленных физических U/I ceiling, безопасного containment и **консервативного полного времени до физического OFF**. Неизвестные/отрицательные/NaN/inf/replayed данные → запрос OFF по DATA; превышение U/I/T → SAFETY STOP с приоритетом над «готовым» финальным током; исчерпание wall/possible-ON/Ah/Wh вместе с запасом на physical OFF → LIMIT STOP; лишь при независимой квалификации выдержки и I ≤ Iend выдается `REQUEST_OFF_ENDPOINT`. `OBSERVE` возможен только при полностью квалифицированных данных и запасе бюджета. Результат **не является подтверждением физического OFF**, не включает U/I/ON/SET и не может сам засчитывать завершение: `may_actuate=False`, `can_claim_completed=False`, `physical_off_proven=False`.

`ManufacturerFinishReview` получил необязательное `program`; оно допустимо **только** при точном `SEPARATE_FINISH_REQUIRED` с тем же документом-первоисточником. Иной источник либо попытка привязать числовой FINISH к MAIN_ONLY отклоняются. Параметры хранятся типизированно в **существующей append-only** записи `battery_service_reviews.evidence_json` с сохранением старого формата без поля `program`. `main_manufacturer_finish_source` на реальной MAIN-ветке показывает наличие рассмотренного числового плана и его источник, но `numeric_program_authorized=False`; не создаёт независимый контроллер.

## Приёмка

Тесты в `tests/test_d08_manufacturer_finish_program.py` покрывают запрещённые значения, точный JSON/SQLite roundtrip, реальные источники с несовпадающей моделью, приоритет Safety→Limit→Endpoint→Observe, недостаточную выдержку, неизвестное containment, reserve до OFF, невозможность засчитать запрос OFF за физическое завершение. Вторая группа регрессии `tests/test_d08_manufacturer_finish_review.py` проверяет NORMAL MAIN/receipt/UI. Совместный тестовый набор D08/Native/DESULF/MAIN/MIX/START, D18 BW600 и виртуальный RD6018/ESP: **243 PASS / 217 subtests PASS**; `git diff --check` PASS.

## Оставшийся барьер до эксплуатации

Это готовая автономная числовая **политика**, но не отдельная исполняемая стадия FINISH. Для реального запуска требуются конкретный manufacturer's FINISH документ для фактической АКБ, проверенные числовые пределы, привязка без второго владельца к текущему ExecutionPort/Stage, независимый OFF/through-OFF proof и аппаратные тесты на полном source-matched BOT+ESP. Отсутствие этих входов не должно скрываться как технический долг CI: положительный физический допуск сейчас отсутствует. 900 s ESP lease и другие ранее принятые защиты не менялись. Ни node104, ни ESP, ни HA, ни RD6018/BW600/XH не затронуты.
