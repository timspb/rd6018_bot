# План выпуска RD6018 / BW600 — функциональные автономные спринты

Дата: 2026-12-01. Базовый HEAD перед декомпозицией: `0414c218`. Приоритет — практически работоспособный комплекс диагностики/обслуживания АКБ, не расширение CI. Все изменения — модульно; новые контроллеры, вторые журналы, второй clock, параллельный исполнитель и искусственные подписи запрещены. Сохранить канон НИР `E:\CODEX\Pb-Research`, ветку `research/pb-acid-nir`, head `504f1d87cba1d8270d016127a923e02c4f27a503` как зафиксированный исходный ориентир до отдельной новой проверки HEAD.

## S1 — RD-only NORMAL MAIN / модельный FINISH

**Цель:** проверяемое завершение обычного заряда, корректное различение electrical endpoint / OFF request / physical OFF / manufacturer additional FINISH. Сделать отдельный типизированный bounded FINISH rule и его проверку в существующем read-only источнике, не перепрошивая исполнительную логику. **Приёмка:** low-I при CC или далёком от Utarget не признаётся endpoint; current-limit clipped не считается CV tail; неподтверждённая телеметрия, неизвестная нижняя граница и отсутствие выдержки не разрешают FINISH; exact model review сохраняется в прежнем registry, legacy читается fail-closed. Существующий MAIN → DONE и terminal OFF не меняются. Отдельная физическая программа FINISH допускается только после метода конкретного производителя и успешного source-matched full-stack dryrun.

## S2 — адаптивная RECOVERY/DESULF

**Цель:** реальные persist-reviewed P01–P12 candidate, альтернатива и их лимиты через один existing budget ledger и единственный stage owner. Сравнение исследования с independent REST и расходом upper-bound; запрещено выдавать synthetic P04 за восстановление в текущем сеансе. **Приёмка:** выбранные профили персистируют/валидируются в существующем журнале и текущей Native сессии, carry-through-OFF, RETRY без нового ON, P11 OFF работает; физический numeric Native RESERVE остаётся HOLD, пока не установлен внешний аппаратный witness.

## S3 — полное программное исполнение RD6018/ESP

**Цель:** полная программная эмуляция версии BOT + ESP (не только несколько unit tests). Проверить все обычные chemistry и intent + Native callbacks, loss/reconnect, lease 900s, crash/restart, user manual controls, execution owner, transcript and physical OFF receipt semantics. **Приёмка:** чистый согласованный source/BOT/firmware, dry-run без новых ложных completion, отчёт с точной версией; только затем вопрос о node104 deploy. Синтетическая VirtualESP — не бинарный ESP8266 и не физическая приёмка.

## S4 — BW600-FX / XH-CDC-MK, разряд и CYCLE

**Цель:** один owner-serialized load/charge switching, BW600 reader, exact mode/readback, external proof and D18 STOP, capacity/partial/load tests + mixed and cycle programs. **Приёмка:** потребление и итоговая измеренная Q/Wh обоснованы real independent OFF and firmware A1–A7; full charge/discharge direction limits and conservative through-OFF budget; no silent resume or software RUN as switch evidence. Доставленный FX и XH revision/pinout пока не квалифицированы, физические выходы без независимой приёмки не трогать.

## S5 — сервисная диагностика, HMI, полевой выпуск

**Цель:** зарегистрированная АКБ → method review → выбор ограниченного профиля → факт выполнения → независимый before/after outcome → эксплуатационное решение и журнал, понятный оператору. **Приёмка:** нет ложного C20/CCA/SOH из I(t), SG или короткого разряда; PASS/HOLD на реальном стенде, полные нормы аварийной остановки/изоляции/восстановления. Обычная автономная RD эксплуатация не блокируется бесконечным накоплением научных shadow-only механизмов.

## Правила спринтов

Работа без микроменеджмента: прочитать владельцев и НИР, внести код, прогнать таргетированную и связанную регрессию + emulator, обновить checkpoint/runbook, git diff --check, commit/push. Сообщение только по существенному результату/жёсткому блокеру, не после каждой команды. Предпочтение прогрессу функций, а не новым тестовым системам. Не расширять доверенную область без физического источника подтверждения. Не проводить действия на node104, RD6018, ESP, BW600 и XH до принятого полного dry-run.
