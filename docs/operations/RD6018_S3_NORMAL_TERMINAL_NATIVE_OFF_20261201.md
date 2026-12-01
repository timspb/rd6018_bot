# S3 / RD-only — физическая завершающая Native R18 проверка обычного NORMAL заряда

Дата: 2026-12-01; исходный коммит `2a360039`, репозиторий `timspb/rd6018_bot`.

## Обнаруженный разрыв

При научно подтверждённом electrical MAIN endpoint `runtime/charge/runtime/normal_completion.py` переводил сессию в DONE, сохранял `DONE_COMPLETION_TERMINAL`/`DONE_OUTPUT_OFF` и выдавал `turn_off=True`. После этого общий `ExecutionPort.execute_controller_actions` выполнял `request_verified_off()`, возвращающий **bool от существующего физического владельца**, не самостоятельный свежий после-командный Native R18 witness. В журнале `NORMAL_CHARGE_COMPLETE` и сервисном отчёте уже фиксировалось намерение завершить NORMAL, хотя специализированный терминальный OFF proof не был частью этой операции.

В наличии уже есть правильный существующий механизм `ExecutionPort.request_verified_off_evidence()` (тот же, что P11): он запрашивает OFF один раз через настоящего владельца и проверяет новый Native callback ESPHome/R18 после выполнения OFF. Не требовались новые контроллеры, иной Modbus writer или изменение safety-lease.

## Исправление

- `normal_completion.py` добавляет к прежнему `turn_off` **строго типизированный внутренний маркер** `normal_completion_off_proof_required=True`. Значение DONE остаётся записанным как **выходное намерение**; это не physical OFF свидетельство.
- `application/execution_port.py` принимает такой пакет только при `turn_off=True`, ровно `log_event=NORMAL_CHARGE_COMPLETE` и полном отсутствии ON, записи V/I, verified enable, P09 reduction, emergency stop и другого P11. В валидном случае вызывает **уже существующий** `request_verified_off_evidence()` с единственным физическим OFF запросом. При отказе/потере Native callback или попытке смешанного пакета — вместо положительного свидетельства вызывается existing sticky quarantine; не генерируется ложный терминальный OFF receipt. Запрещённый смешанный пакет допускает только существующую аварийную OFF команду.
- Результат через `ControllerActionExecutionResult.normal_completion_off_confirmed`, `normal_completion_off_evidence_id`, `normal_completion_off_observed_upper_s` попадает в уже действующий `application/controller_action_execution.py`. Только после положительного verified Native evidence journal пишет отдельное событие `NORMAL_CHARGE_TERMINAL_OFF_CONFIRMED` с `execution-port-off:*` id и временем **наблюдённого** отклика. Это не гарантия худшего будущего времени OFF. При отсутствии доказательства возвращается RuntimeError, а существующий guard остаётся quarantined; успешного события нет.
- Прежние safety limits, MAIN электрический endpoint, модельный FINISH, 900 s deadman, 5 s ESP trip interval и физический владелец неизменны. Нет нового разрешения включения, рестарта либо восстановления.

## Проверка

Тест `tests/test_d08_normal_terminal_off_receipt.py` использует действующий Python `execute_controller_action_batch`, настоящий `ExecutionPort`, `VirtualESP` и Modbus FC06 R18. При свежем синтетическом Native callback — единственный OFF, подтверждённый новый receipt и журнал; при ACK без нового callback — карантин и отсутствие финального подтверждения. Проверены пять смешанных пакетов terminal + ON/SET_U/SET_I/verified enable/P09 reduction: только OFF, без повторного ON и без V/I. Невалидный terminal marker без provenance отклоняется. Обычный OFF без terminal marker остаётся на прежнем пути. `tests/test_d08_main_endpoint.py` подтверждает наличие маркера в настоящем `complete_normal_charge`.

Сфокусированный набор — **75 PASS /61 subtests**. Объединённая D08/MANUFACTURER MAIN/P11/D18/D19/D32/START/VirtualRD/ESP регрессия — **222 PASS /227 subtests**. `git diff --check` PASS.

**Ограничение:** Это реальная интеграция в Python production dispatch с синтетической реализацией ESP, а не физическая приёмка ESP8266 или подтверждение установленной на node104 версии. При недоступной Native подписке программная модель теперь не сообщает подтверждённый terminal OFF; вне тестов вызывается existing runtime containment. Новая запись появляется только после реального подтверждения владельцем. Отдельная модельная стадия FINISH не объявляется выполненной после NORMAL MAIN.

## Уточнение событий и операторской индикации

До подтверждения OFF событие `NORMAL_CHARGE_COMPLETE` больше не выпускается: исходный `complete_normal_charge` выдаёт `NORMAL_MAIN_ENDPOINT_OFF_REQUESTED` и сообщает оператору, что завершён только электрический MAIN endpoint, а физическое выключение ожидается. Именно этот специфический marker требуется в новом проверочном пути `ExecutionPort`. Лишь после действительного нового Native R18 OFF callback приложение пишет `NORMAL_CHARGE_COMPLETE | TERMINAL_OFF_CONFIRMED | witness=execution-port-off:*` и отправляет отдельное неаварийное уведомление. При невозможности подтверждения — отдельное критическое уведомление, штатный quarantine и `RuntimeError`; ложного финального события нет. Это устраняет прежнюю двусмысленность между DONE-intent и завершённым физическим OFF, не меняет исторические журналы.
