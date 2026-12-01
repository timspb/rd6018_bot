# S3 — исправление реального production-пропуска физического OFF после MAIN → DONE

Дата: 2026-12-01; исходный HEAD `af4fb5ea`.

## Обнаруженный дефект

Предыдущий коммит правильно ввёл отдельный Native R18 proof для терминального NORMAL charge, но испытал только `execute_controller_action_batch`/`ExecutionPort` и не включил **решающий production loop**. В `runtime/production_runtime.py::data_logger()` последовательность уже существовала такая: `run_charge_session_tick()` → `complete_normal_charge()` переводит `host.current_stage` в `STAGE_DONE` и записывает `turn_off=True`, `normal_completion_off_proof_required=True` → `record_charge_cycle_journal()` → `elif charge_controller.is_active: await _apply_controller_output_actions(...)`. При `STAGE_DONE`, согласно действующему `ManagedChargeController.is_active`, значение **False**. Следовательно, OFF request мог вообще не дойти до `ExecutionPort`! Это важно: успешные изолированные тесты порта не подтверждали сквозную работоспособность. Исторический `DONE_OUTPUT_OFF` — только намерение, но не измеренное аппаратное выключение.

## Исправление в рабочем runtime

Добавлен маленький чистый `application/charge_action_dispatch_gate.py::requires_charge_action_dispatch`: активная стадия проходит штатным путём; неактивный `Done` пропускает **исключительно** `actions`, содержащие `normal_completion_off_proof_required`, чтобы не потерять защитную терминальную операцию. Даже неверное значение маркера передаётся существующему `ExecutionPort` для OFF containment и карантина, а не теряется фильтром. Обычный `Idle/Done` без маркера остаётся без повторных актуаций; любой активный штатный этап по-прежнему dispatch-ится.

В `runtime/production_runtime.py` единственная ветвь `elif charge_controller.is_active:` заменена на проверку нового предиката **в том же самом месте и под прежним app-wide owner lock**. Никаких дополнительных исполнительных корутин, нового physical owner, таймеров, контроллеров или базы не появилось. `ExecutionPort` и Native R18 proof из `af4fb5ea` продолжают выполнять OFF и выдают подтверждённое `NORMAL_CHARGE_COMPLETE` только после fresh post-command callback; UNKNOWN вызывает quarantine. MANUAL/OFF, P11, DESULF, START и обычные стадии не получили иных допусков.

## Программная приёмка

В `tests/test_d08_normal_terminal_off_receipt.py` добавлен путь на **настоящем `ManagedChargeController`**: current_stage MAIN, `complete_normal_charge` → current_stage DONE, is_active False → проверка нового production gate → действующий `execute_controller_action_batch` + `ExecutionPort` + VirtualESP с единственным FC06 R18 OFF и подтверждённым журналом. Проверены неактивные Idle/Done без маркера и неверный маркер (обязательное прохождение в существующий fail-closed исполнитель). Вместе с прежними тестами пяти смешанных команд, ACK без Native callback и типовых MAIN/P11/D18/BW600/START регрессий — **227 tests PASS /229 subtests PASS**, `git diff --check` PASS. Это **не** CPU-эмуляция ESP8266 и **не** физическая приёмка node104/RD.

## Ограничение для физического выпуска

Полная производственная история DONE по-прежнему персистирует *намерение* до вызова физической команды и не служит доказательством аппарата после аварии/рестарта. Реальная аппаратная приёмка, которую нельзя заменить этим тестом: installed source/firmware identity, последовательность R18 OFF и свежего Native callback после MAIN endpoint, независимое измерение отсутствия тока, предел through-OFF, потери связи/электропитания и отсутствие повторного ON после рестарта. Реальное оборудование в данном спринте не менялось и команды на node104 не посылались.
