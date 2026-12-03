# D34.17 — возврат АКБ после контрольного разряда: состояние D11 и операторский вывод

03.12.2026. Только source/virtual; основание D34.16 PR207, main b9cb36f4→722e2c14. Действующий CASE-002/node104, ESP и safety lease 900s не изменялись. BW600/XH A1–A7 OPEN.

## Обнаруженный действительный дефект семантики

После D34.16 исходный D18 разрешает аналитический исход NO_MATCH→DISPOSITION после CAPACITY FULL, если проверяемая гипотеза не подтверждена. Это корректный маршрут прекращения специальной обработки, однако батарея после настоящего контрольного разряда не возвращена в воспроизводимо заряженное состояние, необходимое для эксплуатации. Прежняя D11 сервисная карточка выводила только «программа завершена» и общий UNKNOWN. Это могло скрыть потребность в штатном заряде.

## Положительная исправленная функция

Вынесен независимый pure module application.research_postcapacity_return, который читает только исходный immutable D18 method, original visit-history, original Native OFF и original ModelFinishResult (если данный метод предусматривает FINISH). Проверяется именно ПОСЛЕДНИЙ исходный D18 CAPACITY FULL. Новая конечная D11 запись в том же исходном canonical writer содержит:
- NOT_APPLICABLE — контрольного полного разряда в программе не было; ничего про готовность к эксплуатации не выводим.
- RECHARGE_REQUIRED — после последнего полного CAPACITY отсутствует последующий подтверждённый оригинальный Native модельный заряд и его предусмотренный производителем FINISH; D11 отдельно помечает requires_model_recharge_before_return=true, return-to-service не доказан.
- MODEL_CHARGE_AFTER_CAPACITY_OBSERVED — есть последующий оригинальный Native COMPLETED, фактический original ExecutionPort native OFF с собственным witness/session/battery; если программа требует FINISH, присутствует его оригинальная завершённая D18 стадия с совпадающим physical terminal OFF, тремя РАЗНЫМИ original аппаратными OFF witness (MAIN/endpoint/terminal), watchdog cleared и точным method_reference. Даже в этом случае дальнейшая эксплуатационная пригодность, настоящий SOC, химический эффект и CCA НЕ доказаны.

Generic Step/REST/MIX/manual ни при каких обстоятельствах не приравниваются к полноценному модельному заряду. Повторный CAPACITY после ранее успешно выполненного заряда снова переводит исход в RECHARGE_REQUIRED, пока не будет нового подтверждённого полного оригинального модельного заряда.

Это только описание проверяемого результата и научная рекомендация, не новое условие работы исходного зарядного устройства и не альтернативный исполнитель. Новый START/заряд/разряд без существующей физической admission и явного решения не вызываются; не модифицируется защищённая hardware safety, таймеры, Native runtime, current guard или D18. Никаких универсальных V/I/SOC порогов.

## UI и исходное заключение

Команда /program использует уже существующий D34.13a операторский экран. При RECHARGE_REQUIRED видимый итог: «После контрольного разряда повторный модельный заряд НЕ ПОДТВЕРЖДЁН. Не возвращать АКБ в эксплуатацию». При MODEL_CHARGE_AFTER_CAPACITY_OBSERVED подтверждает только исторически выполненный модельный метод и отдельно пишет об UNKNOWN SOC/пригодности; исходный D11 REVIEW/ASSESS_OPERATIONAL_FUNCTION остается независимым научным решением и никогда не выдает START. Пары Qout показываются только при прежней независимой D14 сопоставимости.

## Воспроизводимая регрессия

- Оригинальный virtual ONE START → полный MAIN/FINISH → D063 REST → paired CAPACITY FULL → аналитический early DISPOSITION: RECHARGE_REQUIRED, оператор видит предупреждение.
- Оригинальный virtual ONE START → три модельных MAIN+FINISH с тремя отдельными оригинальными watchdog ARM/CLEAR и terminal OFF, два CAPACITY FULL/paired OFF, Step/REST/ANALYSIS: MODEL_CHARGE_AFTER_CAPACITY_OBSERVED, но не заявлено full SOC, восстановление, пригодность.
- Pure variants test_d34_postcapacity_return.py: нет CAPACITY, повторный CAPACITY после завершённого модельного заряда, физический Step вместо модельного заряда, неверные battery/owner/method/witness, неочищенный watchdog, слитые дублированные OFF witness, partial CAPACITY→fail, generic false positives. Все тесты источник D18, virtual hardware is not a physical acceptance.
- tests/test_d34_final_service_disposition.py и tests/test_d34_post_capacity_passive_recharge.py дополнены сквозными assertions.

Оставшийся крупный программный вопрос: multi-purpose NORMAL→независимо обоснованный RECOVERY DESULF/MIX→NORMAL с одной сессией, но независимым review каждого метода; существующая immutable SessionServiceReview.intent/scope пока не поддерживает полную смену физического метода внутри одной сессии. Обходить неявной подменой нельзя. BW600/XH A1–A7 не приняты. Нельзя считать факт FINISH доказательством устранения сульфатации.
