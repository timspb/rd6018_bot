# D34.21 — физический частичный разряд: обязанность оценить заряд при D11

03.12.2026. Только source/virtual; основание main 118b80b7, PR211, postmerge CI Python3.10/3.11/3.12 SUCCESS. CASE-002/node104, ESP, действующий заряд и safety lease900s не изменялись. BW600/XH A1–A7 OPEN.

## Устранённый функциональный пробел

В D34.17 учитывался после FULL C20 запрет выдавать батарею без следующего модельного заряда, но отсутствие FULL_PROTOCOL_RESULT ошибочно воспринималось как отсутствие реальной разрядной дозы. По НИР D13.1 и D11 настоящий PARTIAL, остаточное Q и краткий LOAD_TEST различаются; любой положительный измеренный Qout меняет состояние АКБ, но не становится полной емкостью C20. Опасная остановка запрещает автозаряд ради закрытия красивой программы.

## Реализация

Новый independent PURE read model application/research_postload_obligation.py читает только исходные original D18 method, stage_results, actual paired RD/BW/XH through-OFF, original finalized DischargeTick/Result, measured observed_ah/observed_wh и subsequent original model Native MAIN+manufacturer FINISH receipts. Никаких новых исполнителей, датчиков, писателей, физических разрешений, универсальных порогов.

Для FULL CAPACITY сохраняется original D34.17 RECHARGE_REQUIRED или MODEL_CHARGE_AFTER_CAPACITY_OBSERVED, включая уже принятый исторический протокол без численного event Q. Для фактически исполненных PARTIAL/RESIDUAL_CHARGE с реальным ненулевым Ah и Wh и доказанным физическим OFF возвращается RECHARGE_REQUIRED до следующего реально законченного штатного модельного заряда. После такого заряда результат MODEL_CHARGE_AFTER_DISCHARGE_OBSERVED, однако полный SOC и эксплуатационная пригодность не доказаны. Для краткого LOAD_TEST — CHARGE_STATE_REVIEW_REQUIRED без автоматического навязывания полной зарядки или выдуманного универсального порога существенного DOD. При фактическом STOP_AND_REVIEW/RECONCILE_UNCERTAIN во время исходного D18 CAPACITY/BW разряда исходный операторский status предупреждает о непроверенном физическом OFF, неизвестной дозе и запрете автоматически начинать заряд. Не создаётся фиктивного успешного terminal D18 event.

D11 ServiceDisposition сохраняет прежнюю совместимость, дополнительно записывает postload_discharge_state со статусом, измеренным Ah/Wh, типом нагрузки, ссылкой на предыдущую FULL CAPACITY и последующую штатную зарядку. Функциональный ADEQUATE из D34.20 не дает USE_FOR_REVIEWED_FUNCTION при невыполненной обязанности заряда/charge need review. Никогда не разрешается новый физический START.

## Положительный original виртуальный маршрут

tests/test_d34_postload_partial_discharge.py переиспользует оригинальный actual paired D18 owner, а не задаёт заранее результат: один исходный START, два независимых физически виртуальных PARTIAL-разрядных цикла, реальный original observe_discharge по свежим квалифицированным sample с Ah/Wh, физические RD/BW/XH ON/OFF/through-OFF receipts, два original D18 завершающих события и исходный D11 итог. В отчёте RECHARGE_REQUIRED, не FULL C20, не разрешено эксплуатировать или запускать заряд автоматически. Pure path отдельно сохраняет FULL CAPACITY→manufacturer FINISH и краткий LOAD_TEST. При аварии статус предупреждает и не заряжает. Существующие main/finish/capacity маршруты сохраняются.

## Следующее

Полный stage-local MIX/CONDITIONING и положительный штатный модельный заряд после PARTIAL при самостоятельном независимом допуске остаются к реализации. D34.2 ограничение 2400 sample для длительности уже отменено: потоковый Ah/Wh интегратор отдельный от аналитического окна; реальная долговременная метрология отдельно до физической приёмки. Не заявлять наблюдённое химическое восстановление, SOC или реальную готовность BW600/XH.
