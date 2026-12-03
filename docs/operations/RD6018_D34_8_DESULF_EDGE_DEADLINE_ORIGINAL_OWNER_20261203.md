# D34.8 — невозобновляемый edge-дедлайн оригинального DESULF

**Статус:** SOURCE-ONLY. Ни node104/CASE-002, ни установленная ESP прошивка, ни lease=900 s не изменялись. Это не физическая приёмка и не разрешение реального DESULF.

## Исполняемый положительный маршрут

Сохранён исходный D34.7 маршрут: один сериализованный START → диагноз/актуальная service review → первоначальный Native R18 OFF → original SQLite BEGIN → оригинальный Step бюджет → RESERVE/SET/SETTLE/RETIRE → независимый terminal Native R18 OFF → D18 TREATMENT_EXECUTION → пассивный REST.

Добавлен **модуль** `application.research_desulf_edge_deadline`, который использует *существующий* `ExecutionPort.execute_model_finish_watchdog_action` и его ESP Native readback. Нового физического управляющего порта, алгоритма заряда, потока, watchdog или таблиц нет. Источник `OriginalDesulfBudgetSource` выбирает дополнительный edge-дедлайн только при `edge_deadline_required=True`; исходные независимые физические `ReviewedRecipeBudget/StepContainmentBounds/monitor_bounds` обязательны. Bootstrap проверяет независимо предъявленный положительный `physical_off_upper_s` и `physical-edge:` reference. Сам ESP watchdog **не** выступает источником этого доказательства.

Сразу после BEGIN и **до первого SET** один раз отправляется edge ARM с уникальным `desulf-<uuid>`; подтверждение требует актуальной Native-когорты со связанными `request_id`, generation, armed, tripped и remaining. Предел вычисляется из *исходной* reviewed maximum wall и независимого верхнего OFF, с 1 с запасом и firmware max 7 200 000 ms; продление/повтор ARM запрещены. На дальнейших активных шагах читается текущий watchdog: потеря или expiration инициируют исходную аварийную STOP→OFF→ledger HALT, но не второй SET. После полного RETIRE и отдельного terminal R18 OFF тот же оригинальный порт выполняет CLEAR; неопределённый CLEAR не объявляется успехом D18.

## Исправление реальной Native-семантики

ESP `finish_watchdog_request` — **латчированный идентификатор**, публикуемый на ARM/восстановлении, а не датчик периодического времени. Прежняя общая `age_s <= 5 s` для всех полей делала длинное реальное наблюдение невозможным. В `runtime.physical.transports.esp128_finish_watchdog` проверка 5 с сохраняется для `armed/tripped/generation/remaining_s`; `request_id` должен принадлежать **тому же connection_generation**, но сохраняет значение внутри соединения между событиями. При новом ARM обязательна публикация exact request после отправки команды, CLEAR проверяет прежний exact request и новый динамический отклик. Нельзя считать старый request callback доказательством **нового ARM**.

## Физическая граница

Прошивочный watchdog вызывает **Modbus OFF**, но сам по себе не обеспечивает отключение при пропадании питания ESP, зависании микроконтроллера или неисправности Modbus. Даже измеренный успешный OFF не является доказанным будущим worst-case. Независимый physical through-OFF upper-bound owner на установленном node104 ещё **не принят и не подключён**; нельзя подменять его программным временем или регулярным renew lease 900 s. До физического эксперимента на свободном безопасном стенде real START должен оставаться HOLD при отсутствии такого источника. `rd6018_finish_watchdog` — существующий firmware/Native интерфейс; нового flash эта задача не производит.

## Приёмка

`tests/test_d34_8_original_desulf_edge_deadline.py`: виртуальные original SQLite/start/Step/D18, один ARM/один CLEAR/нет дополнительного ON, original RETIRE и Native OFF, неопределённый ARM до SET, потерянный Native во время SET, неопределённый CLEAR, отсутствующий независимый физический источник и предел длительности. `tests/test_d08_finish_watchdog_native_connector.py`: долгоживущий latch request при свежих динамических полях, отказ устаревших динамических полей, корреляция новых generation/request callback. Проверки **34/34 PASS** для расширенного нового+коннекторного набора при первичном прогоне. Итог расширенной локальной матрицы и GitHub CI учитывать после завершения. Эти виртуальные проверки не объявлять hardware acceptance.

**Дальше:** отдельная аппаратная физическая приёмка независимой гарантии OFF, затем подключение прошитого и подтверждённого источника к оригинальному ExecutionPort вне действующей CASE-002. После этого — методологическая валидация реальных модельных режимов и D18 контроль ёмкости после фактически полного NORMAL/FINISH и REST.
